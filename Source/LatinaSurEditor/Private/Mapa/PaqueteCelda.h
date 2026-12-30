#pragma once

#include "CoreMinimal.h"

class FJsonObject;

/** Una malla del paquete. Los datos son vistas sobre la memoria del paquete: valen mientras viva. */
struct FMallaCelda
{
	FString Nombre;
	FString Tipo;
	/** Posición del actor en centímetros del juego. Los vértices son relativos a ella. */
	FVector Origen = FVector::ZeroVector;
	TConstArrayView<FVector3f> Posiciones;
	TConstArrayView<FVector3f> Normales;
	TArray<TConstArrayView<FVector2f>> UVs;
	/** R, G, B, A tal como salen del script, sin convertir. */
	TConstArrayView<uint8> Colores;
	TConstArrayView<int32> Indices;
	TConstArrayView<uint8> MaterialDeTriangulo;
	TArray<FString> Materiales;
	TSharedPtr<FJsonObject> Datos;
};

/** Copias de un modelo. Por copia: x, y, z, giro y cabeceo en grados, escala en x, y, z y dos datos libres. */
struct FCopiasCelda
{
	static constexpr int32 PorCopia = 10;

	FString Tipo;
	FString Modelo;
	TConstArrayView<float> Valores;

	int32 Num() const { return Valores.Num() / PorCopia; }
	const float* Copia(int32 I) const { return &Valores[I * PorCopia]; }
};

/** Una luz de interior. Posición en centímetros del juego, medidas en centímetros. */
struct FLuzCelda
{
	FVector Sitio = FVector::ZeroVector;
	FRotator Giro = FRotator::ZeroRotator;
	float Ancho = 0, Alto = 0, Lumenes = 0, Kelvin = 4000, Alcance = 1000;
	bool bSombra = true;
};

/** Fichero .lsc que escribe Herramientas/mapa/paquetes.py. */
class FPaqueteCelda
{
public:
	bool Carga(const FString& Ruta, FString& Error);

	TArray<FMallaCelda> Mallas;
	TArray<FCopiasCelda> Copias;
	TArray<FLuzCelda> Luces;

private:
	TArray64<uint8> Bytes;
};