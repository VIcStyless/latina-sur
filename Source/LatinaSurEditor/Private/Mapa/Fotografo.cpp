#include "Mapa/Fotografo.h"

#include "AssetCompilingManager.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Containers/Ticker.h"
#include "Editor/EditorPerformanceSettings.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "ImageUtils.h"
#include "LatinaSurMapaToolset.h"
#include "TextureResource.h"
#include "UObject/StrongObjectPtr.h"

namespace
{
	/** Lo que se espera, como mucho, a que se compilen sombreadores y mallas antes de disparar. */
	constexpr double EsperaMaxima = 180.0;

	class FSesion
	{
	public:
		FSesion(UWorld& InMundo, const FString& InCarpeta, const TArray<FLatinaSurEncuadre>& InEncuadres, const LatinaSur::FAjustesFoto& InAjustes, TFunction<void(const TArray<FString>&, const FString&)> InFin)
			: Mundo(&InMundo), Carpeta(InCarpeta), Encuadres(InEncuadres), Ajustes(InAjustes), Fin(MoveTemp(InFin))
		{
			Lienzo.Reset(NewObject<UTextureRenderTarget2D>());
			Lienzo->ClearColor = FLinearColor::Black;
			Lienzo->TargetGamma = 2.2f;
			// La imagen final ya sale con su gamma; el color propio sale lineal y lo codifica el lienzo sRGB. Al revés, todo queda lavado
			Lienzo->InitCustomFormat(Ajustes.Tamano.X, Ajustes.Tamano.Y, PF_B8G8R8A8, /*bInForceLinearGamma*/ !Ajustes.bSoloColor);
			Lienzo->UpdateResourceImmediate(true);

			Camara.Reset(NewObject<USceneCaptureComponent2D>());
			Camara->bCaptureEveryFrame = false;
			Camara->bCaptureOnMovement = false;
			Camara->bAlwaysPersistRenderingState = true;
			Camara->bUseRayTracingIfEnabled = true;
			Camara->TextureTarget = Lienzo.Get();
			Camara->CaptureSource = Ajustes.bSoloColor ? SCS_BaseColor : SCS_FinalColorLDR;
			Camara->ShowFlags.SetTemporalAA(true);
			Camara->ShowFlags.SetSeparateTranslucency(true);
			// El motor quita Lumen de estas cámaras si no se le pide
			FPostProcessSettings& P = Camara->PostProcessSettings;
			P.bOverride_DynamicGlobalIlluminationMethod = P.bOverride_ReflectionMethod = P.bOverride_LumenSurfaceCacheResolution = true;
			P.DynamicGlobalIlluminationMethod = EDynamicGlobalIlluminationMethod::Lumen;
			P.ReflectionMethod = EReflectionMethod::Lumen;
			P.LumenSurfaceCacheResolution = 1.f;
			Camara->RegisterComponentWithWorld(&InMundo);

			// En segundo plano el editor baja a 3 fotogramas por segundo
			UEditorPerformanceSettings* Rendimiento = GetMutableDefault<UEditorPerformanceSettings>();
			bFrenaba = Rendimiento->bThrottleCPUWhenNotForeground;
			Rendimiento->bThrottleCPUWhenNotForeground = false;
			Encuadra();
		}

		~FSesion()
		{
			GetMutableDefault<UEditorPerformanceSettings>()->bThrottleCPUWhenNotForeground = bFrenaba;
			if (Camara->IsRegistered())
			{
				Camara->UnregisterComponent();
			}
		}

		/** Falso cuando ha terminado. */
		bool Tic()
		{
			if (!Mundo.IsValid())
			{
				Fin({}, TEXT("Se ha cerrado el mapa a media captura"));
				return false;
			}
			if (FAssetCompilingManager::Get().GetNumRemainingAssets() > 0 && FPlatformTime::Seconds() - Inicio < EsperaMaxima)
			{
				if (Hechos == 0)
				{
					Camara->CaptureScene();              // así pide lo que le falta por compilar
				}
				return true;
			}
			if (Hechos++ < Ajustes.Fotogramas)
			{
				Camara->CaptureScene();
				return true;
			}
			TArray<FColor> Pixeles;
			FReadSurfaceDataFlags Lectura(RCM_UNorm);
			Lectura.SetLinearToGamma(false);
			const FString Ruta = Carpeta / Encuadres[Cual].Nombre + TEXT(".png");
			if (!Lienzo->GameThread_GetRenderTargetResource()->ReadPixels(Pixeles, Lectura))
			{
				Fin({}, TEXT("No se puede leer la imagen de la tarjeta gráfica"));
				return false;
			}
			for (FColor& P : Pixeles)
			{
				P.A = 255;
			}
			if (!FImageUtils::SaveImageByExtension(*Ruta, FImageView(Pixeles.GetData(), Ajustes.Tamano.X, Ajustes.Tamano.Y)))
			{
				Fin({}, FString::Printf(TEXT("No se puede escribir %s"), *Ruta));
				return false;
			}
			Rutas.Add(Ruta);
			if (++Cual == Encuadres.Num())
			{
				Fin(Rutas, FString());
				return false;
			}
			Encuadra();
			return true;
		}

	private:
		void Encuadra()
		{
			const FLatinaSurEncuadre& E = Encuadres[Cual];
			Camara->ProjectionType = E.AnchoOrto > 0.f ? ECameraProjectionMode::Orthographic : ECameraProjectionMode::Perspective;
			Camara->OrthoWidth = E.AnchoOrto;
			Camara->FOVAngle = E.Angulo;
			Camara->SetWorldLocationAndRotation(E.Posicion, E.Giro);
			Camara->bCameraCutThisFrame = true;
			Hechos = 0;
			Inicio = FPlatformTime::Seconds();
		}

		TWeakObjectPtr<UWorld> Mundo;
		FString Carpeta;
		TArray<FLatinaSurEncuadre> Encuadres;
		LatinaSur::FAjustesFoto Ajustes;
		TFunction<void(const TArray<FString>&, const FString&)> Fin;
		TStrongObjectPtr<UTextureRenderTarget2D> Lienzo;
		TStrongObjectPtr<USceneCaptureComponent2D> Camara;
		TArray<FString> Rutas;
		int32 Cual = 0;
		int32 Hechos = 0;
		double Inicio = 0.0;
		bool bFrenaba = false;
	};
}

void LatinaSur::Fotografia(UWorld& Mundo, const FString& Carpeta, const TArray<FLatinaSurEncuadre>& Encuadres, const FAjustesFoto& Ajustes, TFunction<void(const TArray<FString>&, const FString&)> Fin)
{
	TSharedRef<FSesion> Sesion = MakeShared<FSesion>(Mundo, Carpeta, Encuadres, Ajustes, MoveTemp(Fin));
	FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([Sesion](float) { return Sesion->Tic(); }));
}