#include "Juego/LatinaSurRecorrido.h"

#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"
#include "WorldPartition/WorldPartitionSubsystem.h"

DEFINE_LOG_CATEGORY_STATIC(LogRecorrido, Log, All);

ULatinaSurRecorrido::ULatinaSurRecorrido()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PrePhysics;
}

bool ULatinaSurRecorrido::Empieza(const FString& Ruta, float Velocidad, float CadaCuanto, bool bSalirAlAcabar)
{
	TArray<FString> Lineas;
	FFileHelper::LoadFileToStringArray(Lineas, *Ruta);
	for (const FString& Linea : Lineas)
	{
		TArray<FString> V;
		if (Linea.ParseIntoArray(V, TEXT(",")) >= 3 && V[0].IsNumeric())
		{
			Puntos.Emplace(FCString::Atod(*V[0]), FCString::Atod(*V[1]), FCString::Atod(*V[2]));
		}
	}
	bSalir = bSalirAlAcabar;
	if (Puntos.Num() < 2 || !GetOwner<ACharacter>())
	{
		UE_LOG(LogRecorrido, Error, TEXT("No se puede recorrer %s: %d puntos"), *Ruta, Puntos.Num());
		SetComponentTickEnabled(false);
		if (bSalir)
		{
			FPlatformMisc::RequestExitWithStatus(false, 1);
		}
		return false;
	}
	Nombre = FPaths::GetBaseFilename(Ruta);
	VelocidadCm = Velocidad * 100.f;
	MetrosFoto = CadaCuanto;
	UCharacterMovementComponent* Mueve = GetOwner<ACharacter>()->GetCharacterMovement();
	Mueve->MaxAcceleration = FMath::Max(2048.f, VelocidadCm * 2.5f);
	UE_LOG(LogRecorrido, Display, TEXT("Recorrido %s: %d puntos a %.0f m/s"), *Nombre, Puntos.Num(), Velocidad);
	Planta(0);
	return true;
}

/** Deja al personaje en un punto de la ruta y espera a que se cargue el barrio a su alrededor. */
void ULatinaSurRecorrido::Planta(int32 Punto)
{
	ACharacter* Quien = GetOwner<ACharacter>();
	Siguiente = FMath::Min(Punto + 1, Puntos.Num() - 1);
	Quien->GetCharacterMovement()->StopMovementImmediately();
	Quien->GetCharacterMovement()->DisableMovement();
	Quien->TeleportTo(Puntos[Punto] + FVector(0, 0, 130), (Puntos[Siguiente] - Puntos[Punto]).GetSafeNormal2D().Rotation(), false, true);
	Anterior = Quien->GetActorLocation();
	bPlantado = true;
	SegundosPlantado = 0;
	SegundosQuieto = 0;
}

void ULatinaSurRecorrido::Apunta(const TCHAR* Que)
{
	const FVector Donde = GetOwner()->GetActorLocation();
	Sucesos.Add({Que, Donde});
	UE_LOG(LogRecorrido, Warning, TEXT("%s en %.0f, %.0f, %.0f (punto %d)"), Que, Donde.X, Donde.Y, Donde.Z, Siguiente);
}

void ULatinaSurRecorrido::TickComponent(float Delta, ELevelTick Tipo, FActorComponentTickFunction* Esta)
{
	Super::TickComponent(Delta, Tipo, Esta);
	ACharacter* Quien = GetOwner<ACharacter>();
	UCharacterMovementComponent* Mueve = Quien->GetCharacterMovement();
	const FVector Aqui = Quien->GetActorLocation();

	if (bPlantado)
	{
		SegundosPlantado += Delta;
		const UWorldPartitionSubsystem* Mundo = GetWorld()->GetSubsystem<UWorldPartitionSubsystem>();
		if (SegundosPlantado > (Milisegundos.IsEmpty() ? 6.0 : 1.0) && (!Mundo || Mundo->IsStreamingCompleted() || SegundosPlantado > 30))
		{
			bPlantado = false;
			Mueve->SetMovementMode(MOVE_Walking);
			Mueve->MaxWalkSpeed = VelocidadCm;
			FotogramasSinMedir = 20;
		}
		return;
	}

	// Lo que ha tardado el fotograma anterior, salvo tras una captura o un traslado
	if (FotogramasSinMedir > 0)
	{
		--FotogramasSinMedir;
	}
	else
	{
		const float Ms = Delta * 1000.f;
		Milisegundos.Add(Ms);
		if (Ms > 50.f)
		{
			Tirones.Emplace(Ms, Aqui);
		}
	}
	const double Paso = FVector::Dist2D(Aqui, Anterior) / 100.0;
	Anterior = Aqui;
	Metros += Paso;
	MetrosDesdeFoto += Paso;
	Segundos += Delta;

	while (Siguiente < Puntos.Num() && FVector::DistSquared2D(Aqui, Puntos[Siguiente]) < FMath::Square(120.f + VelocidadCm * 0.08f))
	{
		++Siguiente;
	}
	if (Siguiente >= Puntos.Num())
	{
		Acaba();
		return;
	}
	if (Aqui.Z < Puntos[Siguiente].Z - 400.f)
	{
		Apunta(TEXT("caida"));
		Planta(Siguiente);
		return;
	}
	SegundosQuieto = Paso < VelocidadCm * 0.01f * Delta * 0.12f ? SegundosQuieto + Delta : 0.0;
	if (SegundosQuieto > 0.6 && Mueve->IsMovingOnGround())
	{
		Quien->Jump();
	}
	if (SegundosQuieto > 2.0)
	{
		Apunta(TEXT("atasco"));
		Planta(FMath::Min(Siguiente + 2, Puntos.Num() - 2));
		return;
	}

	const FVector Hacia = (Puntos[Siguiente] - Aqui).GetSafeNormal2D();
	Quien->AddMovementInput(Hacia, 1.f, true);
	if (AController* Mando = Quien->GetController())
	{
		const FVector Lejos = Puntos[FMath::Min(Siguiente + 5, Puntos.Num() - 1)] - Aqui;
		FRotator Mira = Lejos.Rotation();
		Mira.Pitch = FMath::Clamp(Mira.Pitch, -12.f, 12.f) - 3.f;
		Mando->SetControlRotation(FMath::RInterpTo(Mando->GetControlRotation(), Mira, Delta, 3.f));
	}
	if (MetrosFoto > 0 && MetrosDesdeFoto > MetrosFoto)
	{
		MetrosDesdeFoto = 0;
		FotogramasSinMedir = 10;
		FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir() / TEXT("Capturas") / Nombre / FString::Printf(TEXT("%03d.png"), ++Fotos), false, false);
	}
}

void ULatinaSurRecorrido::Acaba()
{
	SetComponentTickEnabled(false);
	GetOwner<ACharacter>()->GetCharacterMovement()->MaxWalkSpeed = 480.f;
	TArray<float> Orden = Milisegundos;
	Orden.Sort();
	auto Percentil = [&](double P) { return Orden.IsEmpty() ? 0.f : Orden[FMath::Clamp(FMath::FloorToInt32(P * Orden.Num()), 0, Orden.Num() - 1)]; };
	double Total = 0;
	for (float Ms : Milisegundos)
	{
		Total += Ms;
	}
	Tirones.Sort([](const TPair<float, FVector>& A, const TPair<float, FVector>& B) { return A.Key > B.Key; });
	auto Lista = [](const FVector& D) { return FString::Printf(TEXT("[%.0f, %.0f, %.0f]"), D.X, D.Y, D.Z); };
	TArray<FString> S, T;
	for (const FSuceso& Uno : Sucesos)
	{
		S.Add(FString::Printf(TEXT("{\"que\": \"%s\", \"donde\": %s}"), *Uno.Que, *Lista(Uno.Donde)));
	}
	for (int32 I = 0; I < FMath::Min(40, Tirones.Num()); ++I)
	{
		T.Add(FString::Printf(TEXT("{\"ms\": %.1f, \"donde\": %s}"), Tirones[I].Key, *Lista(Tirones[I].Value)));
	}
	const FString Json = FString::Printf(
		TEXT("{\"ruta\": \"%s\", \"completa\": true, \"metros\": %.0f, \"segundos\": %.1f, \"velocidad_m_s\": %.1f, \"fotogramas\": %d, \"fps_medio\": %.1f, \"ms_p50\": %.2f, \"ms_p95\": %.2f, \"ms_p99\": %.2f, \"ms_max\": %.1f, \"tirones_50ms\": %d,\n\"sucesos\": [%s],\n\"tirones\": [%s]}\n"),
		*Nombre, Metros, Segundos, VelocidadCm / 100.f, Milisegundos.Num(), Total > 0 ? 1000.0 * Milisegundos.Num() / Total : 0.0, Percentil(.5), Percentil(.95), Percentil(.99), Orden.IsEmpty() ? 0.f : Orden.Last(), Tirones.Num(),
		*FString::Join(S, TEXT(", ")), *FString::Join(T, TEXT(", ")));
	const FString Fichero = FPaths::ProjectSavedDir() / TEXT("Recorridos") / Nombre + TEXT(".json");
	FFileHelper::SaveStringToFile(Json, *Fichero, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	UE_LOG(LogRecorrido, Display, TEXT("Recorrido %s acabado: %.0f m, %d atascos o caidas, %d tirones"), *Nombre, Metros, Sucesos.Num(), Tirones.Num());
	if (bSalir)
	{
		FPlatformMisc::RequestExitWithStatus(false, 0);
	}
}

static FAutoConsoleCommandWithWorldAndArgs OrdenRecorre(
	TEXT("LatinaSur.Recorre"), TEXT("LatinaSur.Recorre <ruta.csv> [m/s] [metros entre capturas]: el personaje hace solo la ruta"),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& A, UWorld* Mundo)
	{
		ACharacter* Quien = UGameplayStatics::GetPlayerCharacter(Mundo, 0);
		if (Quien && A.Num())
		{
			ULatinaSurRecorrido* Recorrido = NewObject<ULatinaSurRecorrido>(Quien);
			Recorrido->RegisterComponent();
			Recorrido->Empieza(A[0], A.Num() > 1 ? FCString::Atof(*A[1]) : 15.f, A.Num() > 2 ? FCString::Atof(*A[2]) : 0.f, false);
		}
	}));
