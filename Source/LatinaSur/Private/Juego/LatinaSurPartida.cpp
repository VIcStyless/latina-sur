#include "Juego/LatinaSurPartida.h"

#include "Components/SkeletalMeshComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/GameUserSettings.h"
#include "HAL/IConsoleManager.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurSonido.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

const TArray<FLatinaSurProtagonista>& ULatinaSurPartida::Protagonistas()
{
	static const TArray<FLatinaSurProtagonista> Lista = {
		{TEXT("Nuria Galán"), TEXT("Nuria"), 34, TEXT("Mecánica. Lleva sola el taller que le dejó su padre en Rafael Finat."), TEXT("m01"), TEXT("Si suena raro, es que todavía anda."), FLinearColor(.70f, .20f, .12f), FVector(-61875, 124075, 7316), 11, 1.f, 1.f},
		{TEXT("Rubén Ortuño"), TEXT("Chispa"), 27, TEXT("Electricista por horas. Nadie baja el pumptrack como él."), TEXT("p01"), TEXT("Dame un cable y diez minutos."), FLinearColor(.95f, .62f, .08f), FVector(22700, 153330, 7335), 0, 1.12f, 1.25f},
		{TEXT("Anselmo Viñuela"), TEXT("Anselmo"), 61, TEXT("Mecánico de aviación jubilado. Media vida en Cuatro Vientos."), TEXT("h08"), TEXT("Volar es fácil. Lo caro es el suelo."), FLinearColor(.10f, .36f, .26f), FVector(-155975, 140825, 8618), 200, .88f, .75f},
	};
	return Lista;
}

ULatinaSurPartida* ULatinaSurPartida::Dame(const UObject* Mundo)
{
	const UWorld* W = Mundo ? Mundo->GetWorld() : nullptr;
	return W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<ULatinaSurPartida>() : nullptr;
}

bool ULatinaSurPartida::DePrueba()
{
	static const bool bPrueba = []
	{
		FString Nada;
		return FParse::Value(FCommandLine::Get(), TEXT("LSGuion="), Nada) || FParse::Value(FCommandLine::Get(), TEXT("LSRecorre="), Nada);
	}();
	return bPrueba;
}

void ULatinaSurPartida::Initialize(FSubsystemCollectionBase& Otros)
{
	Super::Initialize(Otros);
	Datos = Cast<ULatinaSurGuardado>(UGameplayStatics::LoadGameFromSlot(Ranura(), 0));
	if (!Datos || Datos->Estados.Num() != Protagonistas().Num())
	{
		Nueva();
	}
}

void ULatinaSurPartida::Nueva()
{
	ULatinaSurGuardado* Antes = Datos;
	Datos = NewObject<ULatinaSurGuardado>(this);
	if (Antes)
	{
		Datos->Volumen = Antes->Volumen;
		Datos->Musica = Antes->Musica;
		Datos->Raton = Antes->Raton;
		Datos->Calidad = Antes->Calidad;
		Datos->bAlReves = Antes->bAlReves;
	}
	for (const FLatinaSurProtagonista& P : Protagonistas())
	{
		FLatinaSurEstado& E = Datos->Estados.AddDefaulted_GetRef();
		E.Donde = P.Casa;
		E.Hacia = P.Hacia;
		E.Balas.Init(0, ULatinaSurArmas::Todas().Num());
		E.Cargador.Init(-1, ULatinaSurArmas::Todas().Num());
	}
}

void ULatinaSurPartida::Aparta()
{
	TArray<uint8> Bytes;
	if (UGameplayStatics::LoadDataFromSlot(Bytes, Ranura(), 0))
	{
		UGameplayStatics::SaveDataToSlot(Bytes, FString(Ranura()) + TEXT("_anterior"), 0);
	}
}

bool ULatinaSurPartida::HayGuardada() const
{
	return UGameplayStatics::DoesSaveGameExist(Ranura(), 0);
}

bool ULatinaSurPartida::Guarda(const ALatinaSurPersonaje* Quien)
{
	if (Quien)
	{
		Apunta(Quien);
		if (const ALatinaSurCielo* C = ALatinaSurCielo::Del(Quien->GetWorld()))
		{
			Datos->Hora = C->Hora;
			Datos->Dia = C->Dia;
		}
	}
	return UGameplayStatics::SaveGameToSlot(Datos, Ranura(), 0);
}

void ULatinaSurPartida::Apunta(const ALatinaSurPersonaje* Quien)
{
	FLatinaSurEstado& E = Estado();
	E.Donde = Quien->GetActorLocation() - FVector(0, 0, Quien->GetSimpleCollisionHalfHeight());
	E.Hacia = Quien->GetActorRotation().Yaw;
	E.Vida = FMath::Max(Quien->Vida, 20.f);
	E.bColocado = true;
	for (int32 k = 0; k < ULatinaSurArmas::Todas().Num(); ++k)
	{
		E.Balas[k] = Quien->Armas->Balas[k];
		E.Cargador[k] = Quien->Armas->bSuya[k] ? Quien->Armas->EnCargador[k] : -1;
	}
}

void ULatinaSurPartida::Viste(ALatinaSurPersonaje* Quien)
{
	const FLatinaSurEstado& E = Estado();
	Quien->Encarna(Protagonista());
	Quien->Vida = E.Vida;
	for (int32 k = 0; k < ULatinaSurArmas::Todas().Num(); ++k)
	{
		Quien->Armas->bSuya[k] = k == 0 || (E.Cargador.IsValidIndex(k) && E.Cargador[k] >= 0);
		Quien->Armas->Balas[k] = E.Balas.IsValidIndex(k) ? E.Balas[k] : 0;
		Quien->Armas->EnCargador[k] = E.Cargador.IsValidIndex(k) ? FMath::Max(0, E.Cargador[k]) : 0;
	}
	Quien->Armas->Saca(0);
}

void ULatinaSurPartida::Paga(int32 Cuanto)
{
	Estado().Dinero += Cuanto;
	Cambio = Cuanto;
	Cambiado = FPlatformTime::Seconds();
}

bool ULatinaSurPartida::Cobra(int32 Cuanto)
{
	if (Estado().Dinero < Cuanto)
	{
		return false;
	}
	Paga(-Cuanto);
	return true;
}

void ULatinaSurPartida::AplicaAjustes(UObject* Mundo)
{
	ULatinaSurSonido::General = Datos->Volumen;
	ULatinaSurSonido::Musica = Datos->Musica;
	// Bajo, medio, alto y épico
	const int32 Q = FMath::Clamp(Datos->Calidad, 0, 3);
	static const TCHAR* Grupos[] = {TEXT("sg.ViewDistanceQuality"), TEXT("sg.AntiAliasingQuality"), TEXT("sg.ShadowQuality"), TEXT("sg.GlobalIlluminationQuality"), TEXT("sg.ReflectionQuality"), TEXT("sg.PostProcessQuality"), TEXT("sg.TextureQuality"), TEXT("sg.EffectsQuality"), TEXT("sg.FoliageQuality"), TEXT("sg.ShadingQuality")};
	for (const TCHAR* G : Grupos)
	{
		if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(G))
		{
			V->Set(Q, ECVF_SetByGameSetting);
		}
	}
}
