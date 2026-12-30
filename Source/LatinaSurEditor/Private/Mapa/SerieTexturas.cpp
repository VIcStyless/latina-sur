#include "Mapa/SerieTexturas.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Engine/Texture2DArray.h"
#include "ImageCore.h"
#include "ImageUtils.h"
#include "Mapa/ConstructorMallas.h"
#include "Misc/Paths.h"
#include "UObject/Package.h"

UTexture2DArray* LatinaSur::ImportaSerie(const FString& Prefijo, const FString& Nombre, bool bColor, bool bRepite, FString& Error)
{
	const FString Carpeta = FPaths::ProjectDir() / TEXT("Datos/procesados/texturas");
	TArray64<uint8> Datos;
	int32 Lado = 0, Capas = 0;
	for (;; ++Capas)
	{
		const FString Fichero = Carpeta / FString::Printf(TEXT("%s_%02d.png"), *Prefijo, Capas);
		if (!FPaths::FileExists(Fichero))
		{
			break;
		}
		FImage Imagen;
		if (!FImageUtils::LoadImage(*Fichero, Imagen))
		{
			Error = FString::Printf(TEXT("No se puede leer %s"), *Fichero);
			return nullptr;
		}
		Imagen.ChangeFormat(ERawImageFormat::BGRA8, bColor ? EGammaSpace::sRGB : Imagen.GammaSpace);
		if (Capas == 0)
		{
			Lado = Imagen.SizeX;
		}
		if (Imagen.SizeX != Lado || Imagen.SizeY != Lado)
		{
			Error = FString::Printf(TEXT("%s no mide %d x %d"), *Fichero, Lado, Lado);
			return nullptr;
		}
		Datos.Append(Imagen.RawData);
	}
	if (Capas == 0)
	{
		Error = FString::Printf(TEXT("No hay imágenes %s_NN.png en %s"), *Prefijo, *Carpeta);
		return nullptr;
	}

	UPackage* Paquete = CreatePackage(*(RaizGenerado / TEXT("Texturas") / Nombre));
	Paquete->FullyLoad();
	UTexture2DArray* Serie = FindObject<UTexture2DArray>(Paquete, *Nombre);
	const bool bNueva = Serie == nullptr;
	if (bNueva)
	{
		Serie = NewObject<UTexture2DArray>(Paquete, *Nombre, RF_Public | RF_Standalone);
	}
	Serie->PreEditChange(nullptr);
	Serie->Source.Init(Lado, Lado, Capas, 1, TSF_BGRA8, Datos.GetData());
	Serie->SRGB = bColor;
	Serie->CompressionSettings = TC_BC7;
	Serie->MipGenSettings = TMGS_SimpleAverage;
	Serie->AddressX = Serie->AddressY = bRepite ? TA_Wrap : TA_Clamp;
	Serie->AddressZ = TA_Clamp;
	Serie->PostEditChange();
	if (bNueva)
	{
		FAssetRegistryModule::AssetCreated(Serie);
	}
	Paquete->MarkPackageDirty();
	if (GuardaPaquetes({Paquete}).Num())
	{
		Error = FString::Printf(TEXT("No se puede guardar %s"), *Nombre);
		return nullptr;
	}
	return Serie;
}