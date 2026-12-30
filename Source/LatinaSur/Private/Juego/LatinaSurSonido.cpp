#include "Juego/LatinaSurSonido.h"

#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"

float ULatinaSurSonido::General = .8f;
float ULatinaSurSonido::Musica = .6f;

ULatinaSurSonido* ULatinaSurSonido::Yo()
{
	static TStrongObjectPtr<ULatinaSurSonido> Unico;
	if (!Unico.IsValid())
	{
		Unico.Reset(NewObject<ULatinaSurSonido>(GetTransientPackage()));
	}
	return Unico.Get();
}

USoundBase* ULatinaSurSonido::Dame(const FString& Nombre)
{
	ULatinaSurSonido* S = Yo();
	if (const TObjectPtr<USoundBase>* Hay = S->Hechos.Find(Nombre))
	{
		return *Hay;
	}
	USoundBase* Nuevo = LoadObject<USoundBase>(nullptr, *(TEXT("/Game/LatinaSur/Generado/Sonido/S_") + Nombre), nullptr, LOAD_NoWarn | LOAD_Quiet);
	S->Hechos.Add(Nombre, Nuevo);
	return Nuevo;
}

USoundAttenuation* ULatinaSurSonido::Alcance(float Cuanto)
{
	USoundAttenuation* A = NewObject<USoundAttenuation>(this);
	A->Attenuation.FalloffDistance = Cuanto;
	A->Attenuation.AttenuationShapeExtents = FVector(250, 0, 0);
	A->Attenuation.DistanceAlgorithm = EAttenuationDistanceModel::NaturalSound;
	A->Attenuation.dBAttenuationAtMax = -50;
	return A;
}

void ULatinaSurSonido::Suena(const UObject* Donde, const TCHAR* Nombre, const FVector& Sitio, float Volumen, float Tono)
{
	ULatinaSurSonido* S = Yo();
	S->Lejos = S->Lejos ? S->Lejos.Get() : S->Alcance(9000);
	if (USoundBase* Que = Dame(Nombre))
	{
		UGameplayStatics::PlaySoundAtLocation(Donde, Que, Sitio, Volumen * General, Tono * FMath::FRandRange(.96f, 1.04f), 0, S->Lejos);
	}
}

void ULatinaSurSonido::Suena2D(const UObject* Donde, const TCHAR* Nombre, float Volumen)
{
	if (USoundBase* Que = Dame(Nombre))
	{
		UGameplayStatics::PlaySound2D(Donde, Que, Volumen * General);
	}
}

UAudioComponent* ULatinaSurSonido::Pega(USceneComponent* A, const TCHAR* Nombre, float Volumen, float Cuanto)
{
	USoundBase* Que = Dame(Nombre);
	return Que && A ? UGameplayStatics::SpawnSoundAttached(Que, A, NAME_None, FVector::ZeroVector, EAttachLocation::KeepRelativeOffset, false, Volumen * General, 1, 0, Yo()->Alcance(Cuanto), nullptr, false) : nullptr;
}
