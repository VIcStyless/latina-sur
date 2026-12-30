#include "Mapa/PaqueteCelda.h"

#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
	/** Va cortando el bloque de datos en vistas y se niega a salirse de él. */
	struct FCortador
	{
		const uint8* Datos;
		int64 Total;
		int64 Sitio;
		bool bBien = true;

		template <typename T>
		TConstArrayView<T> Toma(int64 Num)
		{
			const int64 Largo = Num * sizeof(T);
			if (Num < 0 || Num > MAX_int32 || Sitio < 0 || Sitio + Largo > Total)
			{
				bBien = false;
				return {};
			}
			const TConstArrayView<T> Vista(reinterpret_cast<const T*>(Datos + Sitio), static_cast<int32>(Num));
			Sitio += Align(Largo, 4);
			return Vista;
		}
	};
}

bool FPaqueteCelda::Carga(const FString& Ruta, FString& Error)
{
	Mallas.Reset();
	Copias.Reset();
	Luces.Reset();
	if (!FFileHelper::LoadFileToArray(Bytes, *Ruta))
	{
		Error = FString::Printf(TEXT("No se puede leer %s"), *Ruta);
		return false;
	}
	uint32 LargoIndice = 0;
	if (Bytes.Num() < 8 || FMemory::Memcmp(Bytes.GetData(), "LSC1", 4) != 0)
	{
		Error = FString::Printf(TEXT("%s no es un paquete de celda"), *Ruta);
		return false;
	}
	FMemory::Memcpy(&LargoIndice, Bytes.GetData() + 4, 4);
	TSharedPtr<FJsonObject> Indice;
	if (8 + static_cast<int64>(LargoIndice) <= Bytes.Num())
	{
		const FString Texto(FUtf8StringView(reinterpret_cast<const UTF8CHAR*>(Bytes.GetData() + 8), LargoIndice));
		FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Texto), Indice);
	}
	if (!Indice)
	{
		Error = FString::Printf(TEXT("El índice de %s está dañado"), *Ruta);
		return false;
	}
	const int64 Inicio = Align(8 + static_cast<int64>(LargoIndice), 16);
	FCortador C{Bytes.GetData() + Inicio, Bytes.Num() - Inicio, 0};

	for (const TSharedPtr<FJsonValue>& Valor : Indice->GetArrayField(TEXT("mallas")))
	{
		const TSharedPtr<FJsonObject>& O = Valor->AsObject();
		FMallaCelda& M = Mallas.AddDefaulted_GetRef();
		M.Nombre = O->GetStringField(TEXT("nombre"));
		M.Tipo = O->GetStringField(TEXT("tipo"));
		const TArray<TSharedPtr<FJsonValue>>& P = O->GetArrayField(TEXT("origen"));
		M.Origen = FVector(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber());
		const int64 NumV = O->GetIntegerField(TEXT("vertices"));
		const int64 NumT = O->GetIntegerField(TEXT("triangulos"));
		C.Sitio = static_cast<int64>(O->GetNumberField(TEXT("inicio")));
		M.Posiciones = C.Toma<FVector3f>(NumV);
		M.Normales = C.Toma<FVector3f>(NumV);
		for (int32 Canal = 0; Canal < O->GetIntegerField(TEXT("uvs")); ++Canal)
		{
			M.UVs.Add(C.Toma<FVector2f>(NumV));
		}
		M.Colores = C.Toma<uint8>(NumV * 4);
		M.Indices = C.Toma<int32>(NumT * 3);
		M.MaterialDeTriangulo = C.Toma<uint8>(NumT);
		for (const TSharedPtr<FJsonValue>& Material : O->GetArrayField(TEXT("materiales")))
		{
			M.Materiales.Add(Material->AsString());
		}
		M.Datos = O->GetObjectField(TEXT("datos"));
		for (const int32 I : M.Indices)
		{
			C.bBien &= I >= 0 && I < NumV;
		}
		for (const uint8 I : M.MaterialDeTriangulo)
		{
			C.bBien &= I < M.Materiales.Num();
		}
	}
	for (const TSharedPtr<FJsonValue>& Valor : Indice->GetArrayField(TEXT("instancias")))
	{
		const TSharedPtr<FJsonObject>& O = Valor->AsObject();
		FCopiasCelda& G = Copias.AddDefaulted_GetRef();
		G.Tipo = O->GetStringField(TEXT("tipo"));
		G.Modelo = O->GetStringField(TEXT("modelo"));
		C.Sitio = static_cast<int64>(O->GetNumberField(TEXT("inicio")));
		G.Valores = C.Toma<float>(static_cast<int64>(O->GetIntegerField(TEXT("copias"))) * FCopiasCelda::PorCopia);
	}
	const TArray<TSharedPtr<FJsonValue>>* LasLuces = nullptr;
	if (Indice->TryGetArrayField(TEXT("luces"), LasLuces))
	{
		for (const TSharedPtr<FJsonValue>& Valor : *LasLuces)
		{
			// x, y, z, giro, cabeceo, ancho, alto, lúmenes, kelvin, alcance y si da sombra
			const TArray<TSharedPtr<FJsonValue>>& V = Valor->AsArray();
			if (V.Num() != 11)
			{
				C.bBien = false;
				break;
			}
			FLuzCelda& L = Luces.AddDefaulted_GetRef();
			L.Sitio = FVector(V[0]->AsNumber(), V[1]->AsNumber(), V[2]->AsNumber());
			L.Giro = FRotator(V[4]->AsNumber(), V[3]->AsNumber(), 0);
			L.Ancho = V[5]->AsNumber();
			L.Alto = V[6]->AsNumber();
			L.Lumenes = V[7]->AsNumber();
			L.Kelvin = V[8]->AsNumber();
			L.Alcance = V[9]->AsNumber();
			L.bSombra = V[10]->AsNumber() > 0;
		}
	}
	if (!C.bBien)
	{
		Error = FString::Printf(TEXT("Los datos de %s no casan con su índice"), *Ruta);
		return false;
	}
	return true;
}