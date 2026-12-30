#include "Juego/LatinaSurGuion.h"

#include "Animation/AnimInstance.h"
#include "Animation/SkeletalMeshActor.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Async/ParallelFor.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformFileManager.h"
#include "HAL/PlatformMisc.h"
#include "Juego/LatinaSurAgente.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurHUD.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurMetro.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurModoJuego.h"
#include "Juego/LatinaSurPartida.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"
#include "Juego/LatinaSurTrafico.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"
#include "WorldPartition/WorldPartitionSubsystem.h"

DEFINE_LOG_CATEGORY_STATIC(LogGuion, Log, All);

ULatinaSurGuion::ULatinaSurGuion()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bTickEvenWhenPaused = true;         // las tiendas y los menús paran el juego, no el guion
}

bool ULatinaSurGuion::Empieza(const FString& Fichero)
{
	TArray<FString> Texto;
	FFileHelper::LoadFileToStringArray(Texto, *Fichero);
	for (const FString& L : Texto)
	{
		TArray<FString> P;
		L.TrimStartAndEnd().ParseIntoArrayWS(P);
		if (P.Num() >= 2 && P[0].IsNumeric())
		{
			const float Espera = FCString::Atof(*P[0]);
			const FString Orden = P[1];
			P.RemoveAt(0, 2);
			Lineas.Add({Espera, Orden, P});
		}
	}
	Nombre = FPaths::GetBaseFilename(Fichero);
	Falta = Lineas.IsEmpty() ? 0 : Lineas[0].Espera;
	Apunta(FString::Printf(TEXT("Guion %s: %d órdenes"), *Nombre, Lineas.Num()));
	return !Lineas.IsEmpty();
}

void ULatinaSurGuion::EndPlay(const EEndPlayReason::Type Por)
{
	Paso = 0;
	PonPaso();
	FCoreDelegates::OnBeginFrame.Remove(Amanece);
	UGameViewportClient::OnScreenshotCaptured().Remove(Oye);
	Super::EndPlay(Por);
}

/** Fija lo que dura la imagen que empieza. Va aquí y no en el tick: desde la 5.8, el tiempo que se cambia dentro de un tick se pierde al acabarlo. */
void ULatinaSurGuion::PonPaso()
{
	if (Paso > 0)
	{
		FApp::SetFixedDeltaTime(Paso);
		FApp::SetUseFixedTimeStep(true);
		bPaso = true;
	}
	else if (bPaso)
	{
		FApp::SetUseFixedTimeStep(false);
		bPaso = false;
	}
}

void ULatinaSurGuion::Apunta(const FString& Texto) const
{
	UE_LOG(LogGuion, Display, TEXT("%s"), *Texto);
#if UE_BUILD_SHIPPING                            // la versión para descargar no escribe registro: van junto a las capturas
	FFileHelper::SaveStringToFile(Texto + LINE_TERMINATOR, *(FPaths::ProjectSavedDir() / TEXT("Capturas") / Nombre / TEXT("notas.txt")),
		FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append);
#endif
}

APlayerController* ULatinaSurGuion::Mando() const
{
	return GetWorld()->GetFirstPlayerController();
}

ALatinaSurBici* ULatinaSurGuion::Bici() const
{
	return Mando() ? Cast<ALatinaSurBici>(Mando()->GetPawn()) : nullptr;
}

void ULatinaSurGuion::AcabaMedida()
{
	Milisegundos.Sort();
	double Total = 0;
	for (float Ms : Milisegundos)
	{
		Total += Ms;
	}
	const int32 N = Milisegundos.Num();
	Apunta(N ? FString::Printf(TEXT("medida %s: %d fotogramas, %.1f fps, p95 %.1f ms, max %.1f ms"), *Midiendo, N, 1000 * N / Total, Milisegundos[FMath::Min(N - 1, int32(N * .95))], Milisegundos.Last()) : TEXT("medida vacía"));
	Milisegundos.Reset();
}

void ULatinaSurGuion::TickComponent(float Delta, ELevelTick Tipo, FActorComponentTickFunction* Esta)
{
	Super::TickComponent(Delta, Tipo, Esta);
	if (!bListo)
	{
		const UWorldPartitionSubsystem* Mundo = GetWorld()->GetSubsystem<UWorldPartitionSubsystem>();
		bListo = !Mundo || Mundo->IsStreamingCompleted();
		return;
	}
	if (const ALatinaSurMisiones* E = Jugando > 0 ? ALatinaSurMisiones::Del(GetWorld()) : nullptr; E && (!E->EnMarcha() || E->Paso != JPaso))
	{
		Andando = 0;                              // el paso ya se ha cumplido por el camino
	}
	if (Andando > 0)                              // va andando a un sitio: el guion espera a que llegue
	{
		ACharacter* Q = Mando() ? Cast<ACharacter>(Mando()->GetPawn()) : nullptr;
		const FVector Donde = Q ? Q->GetActorLocation() - FVector(0, 0, Q->GetSimpleCollisionHalfHeight()) : FVector::ZeroVector;
		const FVector Queda = Meta - Donde;
		const bool bLlega = Q && Queda.Size2D() < 45;
		Andando -= Delta;
		if (Q && !bLlega && Andando > 0)
		{
			Q->AddMovementInput(Queda.GetSafeNormal2D(), 1);
			const FRotator Mira = FMath::RInterpTo(Mando()->GetControlRotation(), FRotator(-6, Queda.Rotation().Yaw, 0), Delta, 3);
			Mando()->SetControlRotation(Mira);
			return;
		}
		const bool bBien = bLlega && FMath::Abs(Queda.Z) < 45;
		Fallos += bBien || Jugando > 0 ? 0 : 1;      // jugando un encargo, si no llega por un lado prueba por otro
		Apunta(FString::Printf(TEXT("%s: a %.0f cm de la meta, %.0f cm de desnivel, en %s"), bBien ? TEXT("ha llegado") : TEXT("[FALLO] no llega"), Queda.Size2D(), Queda.Z, *Donde.ToCompactString()));
		Andando = 0;
	}
	if (Medida > 0)
	{
		Milisegundos.Add(Delta * 1000);
		if ((Medida -= Delta) <= 0)
		{
			AcabaMedida();
		}
	}
	if (Jugando > 0)
	{
		Juega(Delta);
	}
	Sigue(Delta);
	Rueda(Delta);
	Falta -= Delta;
	while (Va < Lineas.Num() && Falta <= 0 && Andando <= 0 && Jugando <= 0)
	{
		const FLinea L = Lineas[Va++];
		if (!Haz(L.Orden, L.Con))
		{
			++Fallos;
			UE_LOG(LogGuion, Warning, TEXT("[FALLO] %s %s"), *L.Orden, *FString::Join(L.Con, TEXT(" ")));
		}
		Falta = Va < Lineas.Num() ? Lineas[Va].Espera : 0;
		if (L.Orden == TEXT("foto"))             // se guarda en el fotograma siguiente: hasta entonces no se mueve nada
		{
			Falta = FMath::Max(Falta, .25f);
		}
	}
	if (Va >= Lineas.Num() && Medida <= 0 && Jugando <= 0)
	{
		Graba.Reset();
		SetComponentTickEnabled(false);
		Apunta(FString::Printf(TEXT("Guion %s acabado: %d fallos"), *Nombre, Fallos));
		FPlatformMisc::RequestExitWithStatus(false, Fallos ? 1 : 0);
	}
}

/** Mueve la cámara del plano en marcha, los figurantes, y guarda el fotograma si se está grabando. */
void ULatinaSurGuion::Rueda(float Delta)
{
	for (FFigura& F : Figuras)
	{
		if (AActor* A = F.Quien.Get())
		{
			FVector P = A->GetActorLocation() + F.V * Delta;
			FHitResult Toca;
			FCollisionQueryParams Sin(TEXT("Figura"), false, A);
			if (GetWorld()->LineTraceSingleByObjectType(Toca, P + FVector(0, 0, 120), P - FVector(0, 0, 200), FCollisionObjectQueryParams(ECC_WorldStatic), Sin))
			{
				P.Z = FMath::FInterpTo(P.Z, Toca.ImpactPoint.Z, Delta, 14);
			}
			A->SetActorLocation(P);
		}
	}
	if (Camara && Dura > 0)
	{
		EnPlano = FMath::Min(EnPlano + Delta, Dura);
		const double L = EnPlano / Dura, T = L * L * (3 - 2 * L) * .55 + L * .45;          // arranca y acaba suave, sin llegar a parar
		FVector P = FMath::Lerp(PlanoDe, PlanoA, T);
		FRotator R(FMath::Lerp(GiroDe.Pitch, GiroA.Pitch, T), FMath::Lerp(GiroDe.Yaw, GiroA.Yaw, T), FMath::Lerp(GiroDe.Roll, GiroA.Roll, T));
		const AActor* Q = Mando() ? Mando()->GetPawn() : nullptr;
		if (bPegada && Q)
		{
			// La cámara va con el vehículo, pero no copia cada bache
			const FRotator Quiere(Q->GetActorRotation().Pitch * .6, Q->GetActorRotation().Yaw, 0);
			Marco = bMarco ? FMath::RInterpTo(Marco, Quiere, Delta, 5) : Quiere;
			bMarco = true;
			P = Q->GetActorLocation() + Marco.RotateVector(P);
			R = FRotator(Marco.Pitch + R.Pitch, Marco.Yaw + R.Yaw, R.Roll);
		}
		if (bVigila && Q)
		{
			const FRotator Hacia = (Q->GetActorLocation() + FVector(0, 0, 60) - P).Rotation();
			Marco = bMarco ? FMath::RInterpTo(Marco, Hacia, Delta, 6) : Hacia;
			bMarco = true;
			R = Marco;
		}
		if (Pulso > 0)
		{
			// El pulso de quien sujeta la cámara: un vaivén lento, otro más vivo y un temblor que casi no se ve
			auto Vaiven = [this](float Semilla) { const float S = float(EnPlano); return .72f * FMath::PerlinNoise1D(S * .55f + Semilla) + .22f * FMath::PerlinNoise1D(S * 1.9f + Semilla * 2) + .06f * FMath::PerlinNoise1D(S * 6.3f + Semilla * 3); };
			P += R.RotateVector(FVector(Vaiven(3.1f), Vaiven(17.7f), Vaiven(31.3f))) * 2.6 * Pulso;
			R += FRotator(Vaiven(47.9f) * .62, Vaiven(63.2f) * .78, Vaiven(81.4f) * .4) * Pulso;
		}
		Camara->SetActorLocationAndRotation(P, R);
		Camara->GetCameraComponent()->SetFieldOfView(FMath::Lerp(AnguloDe, AnguloA, float(T)));
		Lente(float(T));
	}
	if (!Graba.IsEmpty())
	{
		// El paso de tiempo que viene: lo que dura una muestra o, al acabar el fotograma, lo que el obturador está cerrado
		const float Abierto = Obturador / (Fps * Muestras), Cerrado = (1 - Obturador) / Fps;
		if (Camara)
		{
			FPostProcessSettings& C = Camara->GetCameraComponent()->PostProcessSettings;
			C.bOverride_MotionBlurAmount = C.bOverride_MotionBlurMax = C.bOverride_MotionBlurTargetFPS = true;
			C.MotionBlurAmount = Muestra ? 1.f : Abierto / (Abierto + Cerrado);
			C.MotionBlurMax = 40;
			C.MotionBlurTargetFPS = 0;
		}
		Paso = Muestra + 1 < Muestras ? Abierto : Abierto + Cerrado;
		FScreenshotRequest::RequestScreenshot(false);
	}
}

/** El objetivo de la cámara: a qué distancia enfoca, cuánto se abre y una curva de luz más suave, para dar el tono después. */
void ULatinaSurGuion::Lente(float Hecho)
{
	FPostProcessSettings& C = Camara->GetCameraComponent()->PostProcessSettings;
	C.bOverride_DepthOfFieldFocalDistance = C.bOverride_DepthOfFieldFstop = C.bOverride_DepthOfFieldSensorWidth = Diafragma > 0;
	C.DepthOfFieldFocalDistance = FMath::Lerp(FocoDe, FocoA, Hecho);
	C.DepthOfFieldFstop = Diafragma;
	C.DepthOfFieldSensorWidth = 36;
	C.bOverride_FilmSlope = C.bOverride_FilmToe = C.bOverride_FilmShoulder = C.bOverride_FilmWhiteClip = C.bOverride_VignetteIntensity = C.bOverride_FilmGrainIntensity = !Graba.IsEmpty() || Diafragma > 0;
	C.FilmSlope = .82f;
	C.FilmToe = .46f;
	C.FilmShoulder = .34f;
	C.FilmWhiteClip = .05f;
	const ALatinaSurCielo* Cielo = MasLuz != 0 ? ALatinaSurCielo::Del(GetWorld()) : nullptr;
	C.bOverride_AutoExposureBias = Cielo != nullptr;
	C.AutoExposureBias = Cielo ? Cielo->LuzDeCamara() + MasLuz : 0;
	C.VignetteIntensity = 0;
	C.FilmGrainIntensity = 0;
}

/** Suma una muestra; con la última, escribe la media en 16 bits por canal. */
void ULatinaSurGuion::Acumula(int32 Ancho, int32 Alto, const TArray<FColor>& Pixeles)
{
	if (Graba.IsEmpty())
	{
		return;
	}
	static const TArray<float> Lineal = []
	{
		TArray<float> L;
		for (int32 I = 0; I < 256; ++I)
		{
			const float V = I / 255.f;
			L.Add(V <= .04045f ? V / 12.92f : FMath::Pow((V + .055f) / 1.055f, 2.4f));
		}
		return L;
	}();
	const int32 N = Ancho * Alto;
	if (Luz.Num() != N * 3)
	{
		Luz.Init(0, N * 3);
	}
	ParallelFor(Alto, [&](int32 Y)
	{
		const FColor* De = Pixeles.GetData() + int64(Y) * Ancho;
		float* A = Luz.GetData() + int64(Y) * Ancho * 3;
		for (int32 X = 0; X < Ancho; ++X, ++De, A += 3)
		{
			A[0] += Lineal[De->R];
			A[1] += Lineal[De->G];
			A[2] += Lineal[De->B];
		}
	});
	if (++Muestra < Muestras)
	{
		return;
	}
	Muestra = 0;
	TArray<uint16> Sale;
	Sale.SetNumUninitialized(N * 3);
	const float Parte = 1.f / Muestras;
	ParallelFor(Alto, [&](int32 Y)
	{
		for (int64 I = int64(Y) * Ancho * 3, F = I + Ancho * 3; I < F; ++I)
		{
			const float V = Luz[I] * Parte;
			Sale[I] = uint16(FMath::Clamp((V <= .0031308f ? V * 12.92f : 1.055f * FMath::Pow(V, 1 / 2.4f) - .055f) * 65535.f + .5f, 0.f, 65535.f));
			Luz[I] = 0;
		}
	});
	const FString Raiz = FPaths::ProjectSavedDir() / TEXT("Rodaje") / Graba;
	if (!Rollo)
	{
		IPlatformFile& Disco = FPlatformFileManager::Get().GetPlatformFile();
		Disco.CreateDirectoryTree(*FPaths::GetPath(Raiz));
		Rollo.Reset(Disco.OpenWrite(*(Raiz + TEXT(".rgb48"))));
		FFileHelper::SaveStringToFile(FString::Printf(TEXT("%d %d %g"), Ancho, Alto, Fps), *(Raiz + TEXT(".txt")));
	}
	if (!Rollo || !Rollo->Write(reinterpret_cast<const uint8*>(Sale.GetData()), int64(Sale.Num()) * 2))
	{
		++Fallos;
		Apunta(TEXT("no se puede escribir el rollo de ") + Graba);
		Graba.Reset();
	}
	++Cuadro;
}

/** Conduce por el camino calculado, como lo haría alguien con cuidado: mira unos metros por delante y frena en las curvas. */
void ULatinaSurGuion::Sigue(float Delta)
{
	ALatinaSurCoche* C = Mando() ? Cast<ALatinaSurCoche>(Mando()->GetPawn()) : nullptr;
	if (Camino.Num() < 2 || !C)
	{
		return;
	}
	const FVector2D Aqui(C->Suelo());
	// Si al girar se ha dejado un punto atrás, no da vueltas hasta alcanzarlo: sigue desde el más cercano de los que vienen
	// (solo si va hacia allá: en un tramo de ida y vuelta, el carril de vuelta queda al lado y no vale)
	const bool bRiel = Jugando > 0 && JBlindado;
	const FVector2D Frente(C->GetActorForwardVector());
	for (int32 I = EnCamino + 1, Tope = FMath::Min(EnCamino + 12, Camino.Num() - 1); I < Tope && !bRiel; ++I)
	{
		if (FVector2D::DistSquared(Aqui, Camino[I]) < FVector2D::DistSquared(Aqui, Camino[EnCamino]) && FVector2D::DotProduct((Camino[I + 1] - Camino[I]).GetSafeNormal(), Frente) > .4)
		{
			EnCamino = I;
		}
	}
	while (!bRiel && EnCamino + 1 < Camino.Num() && FVector2D::Distance(Aqui, Camino[EnCamino]) < 480 + C->KmH() * 9)
	{
		++EnCamino;
	}
	FVector2D Falta2D = Camino[EnCamino] - Aqui;
	if (Rodea > 0)
	{
		// Lleva un rato parado detras de alguien: se abre un carril y vuelve
		Rodea -= Delta;
		const FVector2D F = FVector2D(C->GetActorForwardVector()).GetSafeNormal();
		Falta2D = F * 900 + FVector2D(-F.Y, F.X) * RodeaPor;
	}
	const float Tuerce = FMath::FindDeltaAngleDegrees(float(C->GetActorRotation().Yaw), float(FMath::RadiansToDegrees(FMath::Atan2(Falta2D.Y, Falta2D.X))));
	// La curva que viene: cuanto más corre y más pesa el coche, más lejos mira para frenar a tiempo
	const float Vista = 700 + FMath::Max(0.f, C->Marcha()) * (C->Ficha().Masa > 2500 ? 2.1f : 1.6f);
	float Curva = 0, Anda = 0;
	for (int32 I = EnCamino; I + 1 < Camino.Num() && Anda < Vista; ++I)
	{
		const FVector2D Tramo = Camino[I + 1] - Camino[I];
		Anda += float(Tramo.Size());
		if (Tramo.SizeSquared() > 400)
		{
			Curva = FMath::Max(Curva, FMath::Abs(FMath::FindDeltaAngleDegrees(float(C->GetActorRotation().Yaw), float(FMath::RadiansToDegrees(FMath::Atan2(Tramo.Y, Tramo.X))))) * (1 - .35f * Anda / Vista));
		}
	}
	const bool bAcaba = EnCamino + 1 >= Camino.Num() && Falta2D.Size() < 900;
	float Quiere = bAcaba ? 0 : VCamino * (1 - .62f * FMath::Clamp(FMath::Max(Curva, FMath::Abs(Tuerce)) / 60, 0.f, 1.f));
	if (bRiel)
	{
		if (UPrimitiveComponent* Caja = Cast<UPrimitiveComponent>(C->GetRootComponent()); Caja && Caja->GetCollisionResponseToChannel(ECC_WorldStatic) != ECR_Ignore)
		{
			Caja->SetCollisionResponseToAllChannels(ECR_Ignore);
			Caja->SetEnableGravity(false);
		}
		JVeloz = FMath::FInterpConstantTo(JVeloz, Quiere, Delta, Quiere > JVeloz ? 260.f : 700.f);
		FVector2D P = Aqui;
		for (float Queda = JVeloz * Delta; Queda > 0;)
		{
			const FVector2D Tramo = Camino[EnCamino] - P;
			const float Largo = float(Tramo.Size());
			if (Largo > Queda)
			{
				P += Tramo / Largo * Queda;
				break;
			}
			P = Camino[EnCamino];
			Queda -= Largo;
			if (EnCamino + 1 >= Camino.Num())
			{
				break;
			}
			++EnCamino;
		}
		FHitResult Pie;
		const FVector Alto(P, C->GetActorLocation().Z);
		if (GetWorld()->LineTraceSingleByObjectType(Pie, Alto + FVector(0, 0, 250), Alto - FVector(0, 0, 900), FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionQueryParams(SCENE_QUERY_STAT(LatinaSurPiloto), false, C)))
		{
			const FRotator Mira(0, C->GetActorRotation().Yaw + FMath::Clamp(Tuerce, -140 * Delta, 140 * Delta), 0);
			C->SetActorLocationAndRotation(Pie.ImpactPoint + (C->GetActorLocation() - C->Suelo()), Mira, false, nullptr, ETeleportType::TeleportPhysics);
			C->Impulsa(Mira.Vector() * JVeloz);
		}
		C->Acelera = C->Volante = 0;
		if (bAcaba && JVeloz < 60)
		{
			Camino.Reset();
		}
		return;
	}
	// Si tiene a alguien delante, afloja para no llegar a tocarlo
	const float Rapido = FMath::Max(0.f, C->Marcha()), Alcanza = 350 + Rapido * .55f + Rapido * Rapido / 1000;
	const FVector Rumbo = (C->GetActorForwardVector() + FVector(Falta2D.GetSafeNormal(), 0)).GetSafeNormal(), Desde = C->GetActorLocation() + Rumbo * (C->Ficha().Largo / 2 - 40);
	FCollisionObjectQueryParams Quien(ECC_Vehicle);
	Quien.AddObjectTypesToQuery(ECC_Pawn);
	FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurPiloto), false, C);
	Fuera.AddIgnoredActor(C->Conductor());
	FHitResult Toca;
	if (GetWorld()->SweepSingleByObjectType(Toca, Desde, Desde + Rumbo * Alcanza, FQuat::Identity, Quien, FCollisionShape::MakeSphere(75), Fuera))
	{
		const ALatinaSurCoche* Otro = Cast<ALatinaSurCoche>(Toca.GetActor());
		const float Suya = Otro ? Otro->Marcha() * float(FVector::DotProduct(Otro->GetActorForwardVector(), Rumbo)) : 0;
		Quiere = FMath::Min(Quiere, FMath::Max(Rodea > 0 ? 260.f : 0.f, Suya) + FMath::Max(0.f, Toca.Distance - 260) * .8f);
		Esperando = Otro && C->KmH() < 4 && FMath::Abs(Suya) < 40 ? Esperando + Delta : FMath::Max(0.f, Esperando - Delta);
		if (Esperando > 14 && Rodea <= 0)
		{
			// Hacia donde quepa: primero por la izquierda, como manda la norma
			for (float Lado : {-1.f, 1.f})
			{
				const FVector De = C->GetActorLocation() + FVector(0, 0, 40), Fr = C->GetActorForwardVector(), Al = C->GetActorRightVector() * Lado;
				FCollisionObjectQueryParams Todo(ECC_Vehicle);
				Todo.AddObjectTypesToQuery(ECC_WorldStatic);
				Todo.AddObjectTypesToQuery(ECC_Pawn);
				FHitResult Nada;
				if (!GetWorld()->SweepSingleByObjectType(Nada, De + Al * 330 + Fr * 100, De + Al * 330 + Fr * 1100, FQuat::Identity, Todo, FCollisionShape::MakeSphere(85), Fuera))
				{
					RodeaPor = Lado * 700;
					Rodea = 2.1f;
					Esperando = 0;
					break;
				}
			}
			Esperando = FMath::Min(Esperando, 11.f);
		}
		Delante = FString::Printf(TEXT("%s a %.0f cm, a %.0f cm/s"), *GetNameSafe(Toca.GetActor()), Toca.Distance, Suya);
	}
	else
	{
		Delante = TEXT("nada");
		Esperando = 0;
	}
	Delante += FString::Printf(TEXT("; quiere %.0f, va a %.0f, tuerce %.0f, punto %d de %d a %.0f cm"), Quiere, C->Marcha(), Tuerce, EnCamino, Camino.Num(), Falta2D.Size());
	C->Volante = FMath::Clamp(Tuerce / 24, -1.f, 1.f);
	C->Acelera = FMath::Clamp((Quiere - C->Marcha()) / 260, -1.f, .8f);
	C->bFrenoMano = false;
	// Contra un árbol o un muro: atrás un poco, con el volante al revés, y a intentarlo otra vez
	Clavado = Quiere > 200 && FMath::Abs(C->Marcha()) < 45 ? Clavado + Delta : 0;
	if (Clavado > 1.8f)
	{
		Clavado = 0;
		Atras = FMath::Abs(Tuerce) > 60 ? 3.6f : 2.4f;
		// Un bolardo o una farola no se quitan: al volver a salir, por el lado que esté libre
		const FVector De = C->GetActorLocation() + FVector(0, 0, 20), Fr = C->GetActorForwardVector();
		for (float Lado : {-1.f, 1.f})
		{
			const FVector Al = C->GetActorRightVector() * Lado * 190;
			FHitResult Nada;
			if (!GetWorld()->SweepSingleByObjectType(Nada, De + Al - Fr * 150, De + Al + Fr * 800, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeSphere(70), Fuera))
			{
				RodeaPor = Lado * 330;
				Rodea = Atras + 1.7f;
				break;
			}
		}
	}
	if (Atras > 0)
	{
		Atras -= Delta;
		C->Acelera = -1;
		C->Volante = Tuerce > 0 ? -1 : 1;
	}
	if (bAcaba && FMath::Abs(C->Marcha()) < 60)
	{
		C->Acelera = C->Volante = 0;
		C->bFrenoMano = true;
		Camino.Reset();
		Apunta(TEXT("el coche ha llegado"));
	}
}

bool ULatinaSurGuion::Haz(const FString& Orden, const TArray<FString>& Con)
{
	APlayerController* M = Mando();
	if (!M)
	{
		return false;
	}
	auto N = [&](int32 k, double SiNo = 0) { return Con.IsValidIndex(k) ? FCString::Atod(*Con[k]) : SiNo; };
	ALatinaSurModoJuego* Modo = GetWorld()->GetAuthGameMode<ALatinaSurModoJuego>();

	if (Orden == TEXT("va"))                     // x y z giro cabeceo: el personaje, a pie, a ese sitio
	{
		ACharacter* Q = Cast<ACharacter>(M->GetPawn());
		if (!Q)
		{
			return false;
		}
		Q->GetCharacterMovement()->StopMovementImmediately();
		Q->TeleportTo(FVector(N(0), N(1), N(2) + 100), FRotator(0, N(3), 0), false, true);
		M->SetControlRotation(FRotator(N(4, -6), N(3), 0));
		return true;
	}
	if (Orden == TEXT("anda"))                   // giro velocidad: el personaje echa a andar hacia ahí
	{
		ACharacter* Q = Cast<ACharacter>(M->GetPawn());
		if (Q)
		{
			Q->GetCharacterMovement()->MaxWalkSpeed = N(1, 170);
			Q->GetCharacterMovement()->bOrientRotationToMovement = true;
			M->SetControlRotation(FRotator(N(2, -6), N(0), 0));
			GetWorld()->GetTimerManager().SetTimerForNextTick([] {});
			Q->GetCharacterMovement()->Velocity = FRotator(0, N(0), 0).Vector() * N(1, 170);
		}
		return Q != nullptr;
	}
	if (Orden == TEXT("viaja"))                  // número de la tecla, de 1 a 8
	{
		return Modo && Modo->Viaja(M->GetPawn(), int32(N(0)) - 1);
	}
	if (Orden == TEXT("hasta"))                  // x y z segundos: el personaje va andando en línea recta, chocando con lo que haya (z, la altura de los pies)
	{
		Meta = FVector(N(0), N(1), N(2));
		Andando = N(3, 20);
		return Cast<ACharacter>(M->GetPawn()) != nullptr;
	}
	if (Orden == TEXT("camara"))                 // x y z giro cabeceo angulo, o "no" para volver al jugador
	{
		if (Con.Num() && Con[0] == TEXT("no"))
		{
			M->SetViewTarget(M->GetPawn());
			return true;
		}
		if (!Camara)
		{
			Camara = GetWorld()->SpawnActor<ACameraActor>();
			Camara->GetCameraComponent()->bConstrainAspectRatio = false;
		}
		Camara->SetActorLocationAndRotation(FVector(N(0), N(1), N(2)), FRotator(N(4), N(3), 0));
		Camara->GetCameraComponent()->SetFieldOfView(N(5, 78));
		M->SetViewTarget(Camara);
		return true;
	}
	if (Orden == TEXT("plano") || Orden == TEXT("pegada") || Orden == TEXT("vigila"))     // segundos y dos veces x y z giro cabeceo angulo: de dónde a dónde va la cámara
	{
		// "pegada": lo mismo, pero medido desde el vehículo o la persona que se lleva. "vigila": va de un sitio a otro sin dejar de mirarlo
		if (!Camara)
		{
			Camara = GetWorld()->SpawnActor<ACameraActor>();
			Camara->GetCameraComponent()->bConstrainAspectRatio = false;
		}
		const int32 B = Con.Num() >= 13 ? 7 : 1;
		Dura = FMath::Max(.05, N(0, 5));
		EnPlano = 0;
		bPegada = Orden == TEXT("pegada");
		bVigila = Orden == TEXT("vigila");
		bMarco = false;
		PlanoDe = FVector(N(1), N(2), N(3));
		GiroDe = FRotator(N(5), N(4), 0);
		AnguloDe = N(6, 60);
		PlanoA = FVector(N(B), N(B + 1), N(B + 2));
		GiroA = FRotator(N(B + 4), N(B + 3), 0);
		AnguloA = N(B + 5, 60);
		M->SetViewTarget(Camara);
		Rueda(0);
		return Con.Num() >= 7;
	}
	if (Orden == TEXT("graba"))                  // nombre [fotogramas por segundo] [muestras] [obturador de 0 a 1], o "no"
	{
		const bool bSi = Con.Num() && Con[0] != TEXT("no");
		if (!bSi && !Graba.IsEmpty())
		{
			Apunta(FString::Printf(TEXT("%s: %d fotogramas"), *Graba, Cuadro));
		}
		Graba = bSi ? Con[0] : FString();
		Rollo.Reset();
		Luz.Reset();
		Cuadro = Muestra = 0;
		Fps = N(1, 24);
		Muestras = FMath::Max(1, int32(N(2, 8)));
		Obturador = FMath::Clamp(N(3, .5), .05, 1.);
		if (bSi && !Oye.IsValid())
		{
			Oye = UGameViewportClient::OnScreenshotCaptured().AddUObject(this, &ULatinaSurGuion::Acumula);
		}
		else if (!bSi && Oye.IsValid())
		{
			UGameViewportClient::OnScreenshotCaptured().Remove(Oye);
			Oye.Reset();
		}
		if (bSi && !Amanece.IsValid())
		{
			Amanece = FCoreDelegates::OnBeginFrame.AddUObject(this, &ULatinaSurGuion::PonPaso);
		}
		Paso = bSi ? Obturador / (Fps * Muestras) : 0;
		return true;
	}
	if (Orden == TEXT("lente"))                  // foco al empezar y al acabar el plano, en cm, diafragma y pasos de luz de más; sin nada, todo nítido
	{
		FocoDe = N(0);
		FocoA = N(1, FocoDe);
		Diafragma = N(2);
		MasLuz = N(3);
		return true;
	}
	if (Orden == TEXT("pulso"))                  // cuánto se mueve la mano que lleva la cámara: 0, en trípode; 1, al hombro
	{
		Pulso = N(0);
		return true;
	}
	if (Orden == TEXT("figura"))                 // cuerpo x y z giro [cm/s]: alguien que está de pie o que camina en línea recta
	{
		const FString Raiz = TEXT("/Game/LatinaSur/Generado/Personas/");
		USkeletalMesh* Malla = Con.Num() ? LoadObject<USkeletalMesh>(nullptr, *(Raiz + TEXT("Mallas/SK_") + Con[0])) : nullptr;
		const float V = N(5);
		UAnimationAsset* Como = LoadObject<UAnimationAsset>(nullptr, *(Raiz + (V > 300 ? TEXT("Anim/MF_Unarmed_Jog_Fwd_LS") : V > 0 ? TEXT("Anim/MF_Unarmed_Walk_Fwd_LS") : TEXT("Anim/MM_Idle_LS"))));
		ASkeletalMeshActor* A = Malla ? GetWorld()->SpawnActor<ASkeletalMeshActor>(FVector(N(1), N(2), N(3)), FRotator(0, N(4) - 90, 0)) : nullptr;
		if (!A || !Como)
		{
			return false;
		}
		A->GetSkeletalMeshComponent()->SetMobility(EComponentMobility::Movable);
		A->GetSkeletalMeshComponent()->SetSkeletalMeshAsset(Malla);
		A->GetSkeletalMeshComponent()->PlayAnimation(Como, true);
		A->GetSkeletalMeshComponent()->SetPlayRate(V > 0 ? V / (V > 300 ? 480.f : 165.f) : 1);
		A->GetSkeletalMeshComponent()->SetPosition(FMath::FRandRange(0.f, 1.f), false);
		Figuras.Add({A, FRotator(0, N(4), 0).Vector() * V});
		return true;
	}
	if (Orden == TEXT("corta"))                  // quita a los figurantes y suelta la cámara
	{
		for (const FFigura& F : Figuras)
		{
			if (F.Quien.IsValid())
			{
				F.Quien->Destroy();
			}
		}
		Figuras.Reset();
		Dura = 0;
		M->SetViewTarget(M->GetPawn());
		return true;
	}
	if (Orden == TEXT("foto"))                   // nombre [hud]
	{
		if (Con.IsEmpty())
		{
			return false;
		}
		FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir() / TEXT("Capturas") / Nombre / Con[0] + TEXT(".png"), Con.Num() > 1, false);
		return true;
	}
	if (Orden == TEXT("orden"))                  // orden de consola
	{
		M->ConsoleCommand(FString::Join(Con, TEXT(" ")));
		return true;
	}
	if (Orden == TEXT("usa"))                    // la tecla E
	{
		if (ALatinaSurPersonaje* Q = Cast<ALatinaSurPersonaje>(M->GetPawn()))
		{
			return Q->Usa();
		}
		if (ALatinaSurBici* B = Bici())
		{
			B->Baja(N(0) > 0);
			return Bici() == nullptr;
		}
		if (ALatinaSurCoche* C = Cast<ALatinaSurCoche>(M->GetPawn()))
		{
			return C->Baja(N(0) > 0);
		}
		if (ALatinaSurAvion* A = Cast<ALatinaSurAvion>(M->GetPawn()))
		{
			return A->Baja(N(0) > 0);
		}
		return false;
	}
	ALatinaSurMando* J = Cast<ALatinaSurMando>(M);
	ALatinaSurPersonaje* Yo = J ? J->Persona() : nullptr;
	if (Orden == TEXT("coche"))                  // modelo x y z giro: pone un coche en ese sitio, con el jugador dentro; con "carril", en el carril más cercano
	{
		FVector Donde(N(1), N(2), N(3));
		float Hacia = N(4);
		if (Con.IsValidIndex(5) && Con[5] == TEXT("carril"))
		{
			const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
			float S = 0;
			FVector F = FVector::ForwardVector;
			const int32 L = Red ? Red->Cercano(Donde, 9000, &S) : INDEX_NONE;
			if (L == INDEX_NONE)
			{
				return false;
			}
			Donde = Red->En(L, S, &F);
			Hacia = F.Rotation().Yaw;
		}
		ALatinaSurCoche* C = Con.Num() ? ALatinaSurCoche::Crea(GetWorld(), ALatinaSurCoche::Cual(Con[0]), Donde + FVector(0, 0, 12), Hacia, true, .5f, 2) : nullptr;
		return C && Yo && Yo == M->GetPawn() && C->Monta(Yo);
	}
	if (Orden == TEXT("patrulla"))               // x y z giro [cm/s], o "tras" cm a_la_derecha cm/s: una patrulla con las luces puestas, parada o persiguiendo
	{
		ALatinaSurPolicia* P = ALatinaSurPolicia::Del(GetWorld());
		const APawn* Q = M->GetPawn();
		if (P && Q && Con.Num() && Con[0] == TEXT("tras"))
		{
			return P->PonDetras(N(1), N(2), N(3));
		}
		return P && P->Pon(FVector(N(0), N(1), N(2) + 14), N(3), N(4));
	}
	if (Orden == TEXT("aparca"))                 // modelo x y z giro: un coche vacío con las luces dadas
	{
		const int32 Cual = Con.Num() > 4 ? ALatinaSurCoche::Cual(Con[0]) : INDEX_NONE;
		ALatinaSurCoche* C = Cual >= 0 ? ALatinaSurCoche::Crea(GetWorld(), Cual, FVector(N(1), N(2), N(3) + 14), N(4), true) : nullptr;
		if (C)
		{
			C->bLuces = C->bFrenoMano = true;
		}
		return C != nullptr;
	}
	if (Orden == TEXT("conduce"))                // gas volante [freno de mano]
	{
		ALatinaSurCoche* C = Cast<ALatinaSurCoche>(M->GetPawn());
		if (C)
		{
			C->Acelera = N(0);
			C->Volante = N(1);
			C->bFrenoMano = N(2) > 0;
		}
		return C != nullptr;
	}
	if (Orden == TEXT("ruta"))                   // clave o "x y z", y cm/s: el coche va solo por las calles hasta allí
	{
		ALatinaSurCoche* C = Cast<ALatinaSurCoche>(M->GetPawn());
		const APawn* Q = Bici() ? static_cast<APawn*>(Bici()) : C;      // en moto, por las mismas calles
		const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
		const ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
		const ALatinaSurMisiones::FLugar* L = E && Con.Num() ? E->Lugar(Con[0]) : nullptr;
		const FVector Fin = L ? L->Donde : FVector(N(0), N(1), N(2));
		TArray<int32> Carriles;
		Camino.Reset();
		EnCamino = 0;
		VCamino = L ? N(1, 1100) : N(3, 1100);
		const FVector F = Q ? Q->GetActorForwardVector() : FVector::ForwardVector;
		if (!Q || !Red || !Red->Camino(Q->GetActorLocation(), &F, Fin, Carriles))
		{
			return false;
		}
		Red->Traza(Carriles, Q->GetActorLocation(), Fin, Camino);
		Apunta(FString::Printf(TEXT("camino de %d carriles y %d puntos"), Carriles.Num(), Camino.Num()));
		if (ALatinaSurBici* B = Bici())
		{
			TArray<FVector> Linea;
			for (const FVector2D& P : Camino)
			{
				Linea.Emplace(P.X, P.Y, B->GetActorLocation().Z);
			}
			B->Pilota(Linea, VCamino, nullptr, true);
			Camino.Reset();
			return Linea.Num() >= 8;
		}
		return Camino.Num() > 1;
	}
	if (Orden == TEXT("avion"))                  // modelo [x y z giro]: el jugador, a los mandos de una avioneta
	{
		ALatinaSurAvion* A = nullptr;
		if (Con.Num() > 3)
		{
			A = ALatinaSurAvion::Crea(GetWorld(), int32(N(0)), FVector(N(1), N(2), N(3)), N(4));
			if (A && N(5) > 0)
			{
				A->V = FRotator(0, N(4), 0).Vector() * N(5);
				A->Gas = .8f;
			}
		}
		else
		{
			for (TActorIterator<ALatinaSurAvion> It(GetWorld()); It; ++It)
			{
				A = It->EstaLibre() && It->Modelo == int32(N(0)) ? *It : A;
			}
		}
		return A && Yo && A->Monta(Yo);
	}
	if (Orden == TEXT("vuela"))                  // gas giro cabeceo: gas de 0 a 1 y hacia dónde mirar
	{
		ALatinaSurAvion* A = Cast<ALatinaSurAvion>(M->GetPawn());
		if (A)
		{
			A->Gas = N(0);
			A->bFrena = N(0) <= 0 && N(3) > 0;
			M->SetControlRotation(FRotator(N(2), N(1), 0));
		}
		return A != nullptr;
	}
	if (Orden == TEXT("arma"))                   // cuál [balas]
	{
		if (Yo)
		{
			Yo->Armas->Coge(int32(N(0)), int32(N(1, 60)));
			Yo->Armas->Saca(int32(N(0)));
		}
		return Yo && Yo->Armas->Cual == int32(N(0));
	}
	if (Orden == TEXT("mira"))                   // giro cabeceo
	{
		M->SetControlRotation(FRotator(N(1), N(0), 0));
		return true;
	}
	if (Orden == TEXT("apuntando") || Orden == TEXT("ataca"))     // 1 o 0
	{
		if (Yo)
		{
			Orden == TEXT("ataca") ? Yo->Ataca(N(0) > 0) : Yo->Apunta(N(0) > 0);
		}
		return Yo != nullptr;
	}
	if (Orden == TEXT("trepa"))
	{
		return Yo && Yo->Trepa();
	}
	if (Orden == TEXT("maton"))                  // metros por delante [arma]
	{
		if (!Yo)
		{
			return false;
		}
		const FVector D = Yo->GetActorLocation() + FRotator(0, M->GetControlRotation().Yaw, 0).Vector() * N(0, 8) * 100 - FVector(0, 0, 92);
		return ALatinaSurAgente::Crea(GetWorld(), D, M->GetControlRotation().Yaw + 180, 1, int32(N(1, 0))) != nullptr;
	}
	if (Orden == TEXT("avisa"))                  // nivel de búsqueda, de 0 a 5
	{
		ALatinaSurPolicia* P = ALatinaSurPolicia::Del(GetWorld());
		if (P)
		{
			N(0) > 0 ? P->PonNivel(int32(N(0))) : P->Olvida();
		}
		return P != nullptr;
	}
	if (Orden == TEXT("tren"))                   // tren <vía 0|1> <metros desde la parada>
	{
		ALatinaSurMetro* T = ALatinaSurMetro::Del(GetWorld());
		return T && T->Pon(int32(N(0)), N(1));
	}
	if (Orden == TEXT("monta"))                  // monta <vía> x y: deja al personaje dentro del tren, en metros desde su centro
	{
		const ALatinaSurMetro* T = ALatinaSurMetro::Del(GetWorld());
		float G = 0;
		const FVector D = T ? T->Dentro(int32(N(0)), FVector(N(1), N(2), 1.1), &G) : FVector::ZeroVector;
		APawn* Quien = M->GetPawn();
		if (D.IsZero() || !Quien)
		{
			return false;
		}
		Quien->TeleportTo(D + FVector(0, 0, 100), FRotator(0, G, 0), false, true);
		M->SetControlRotation(FRotator(-6, G, 0));
		return true;
	}
	if (Orden == TEXT("hora"))                   // hora [lluvia de 0 a 1]
	{
		ALatinaSurCielo* C = ALatinaSurCielo::Del(GetWorld());
		if (C)
		{
			C->PonHora(N(0));
			C->QuiereLluvia = C->Lluvia = N(1);
		}
		return C != nullptr;
	}
	if (Orden == TEXT("pantalla"))               // juego, inicio, pausa, mapa, ajustes, controles, protagonistas, telefono, misiones, creditos
	{
		static const TCHAR* Todas[] = {TEXT("juego"), TEXT("inicio"), TEXT("pausa"), TEXT("mapa"), TEXT("ajustes"), TEXT("controles"), TEXT("protagonistas"), TEXT("telefono"), TEXT("tienda"), TEXT("misiones"), TEXT("creditos")};
		for (int32 k = 0; J && k < int32(UE_ARRAY_COUNT(Todas)); ++k)
		{
			if (Con.Num() && Con[0] == Todas[k])
			{
				J->Abre(ELatinaSurPantalla(k));
				return true;
			}
		}
		return false;
	}
	if (Orden == TEXT("elige"))                  // número de la opción del menú, desde 1
	{
		if (!J || !J->Opciones.IsValidIndex(int32(N(0)) - 1) || !J->Opciones[int32(N(0)) - 1].Elige)
		{
			return false;
		}
		const TFunction<void()> F = J->Opciones[int32(N(0)) - 1].Elige;
		F();
		return true;
	}
	if (Orden == TEXT("encarna"))                // 0 a 2
	{
		const ULatinaSurPartida* P = ULatinaSurPartida::Dame(M);
		return J && ((P && P->Datos->Quien == int32(N(0))) || J->Encarna(int32(N(0))));
	}
	if (Orden == TEXT("encargo"))                // clave: empieza; "salta": da el paso por hecho; "deja"
	{
		ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
		if (!E || Con.IsEmpty())
		{
			return false;
		}
		if (Con[0] == TEXT("salta"))
		{
			E->Salta();
			return true;
		}
		if (Con[0] == TEXT("deja"))
		{
			E->Deja();
			return !E->EnMarcha();
		}
		const int32 K = ALatinaSurMisiones::Historia().IndexOfByPredicate([&](const FLatinaSurMision& X) { return Con[0] == X.Clave; });
		return E->Empieza(K);
	}
	if (Orden == TEXT("juega"))                  // clave [segundos] [1: sin que cuenten los golpes ni la policía]: hace el encargo entero, paso a paso. El jugador tiene que estar junto a su letrero
	{
		ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
		for (const FLatinaSurMision& X : ALatinaSurMisiones::Historia())     // si el encargo de antes no ha salido, se da por hecho: cada uno se prueba por su cuenta
		{
			if (Con.Num() && Con[0] == X.Clave && *X.Antes && !ULatinaSurPartida::Dame(this)->Hecha(X.Antes))
			{
				ULatinaSurPartida::Dame(this)->Datos->Hechas.Add(X.Antes);
			}
		}
		if (!E || Con.IsEmpty() || !E->Toca() || !E->EnMarcha() || Con[0] != ALatinaSurMisiones::Historia()[E->Cual].Clave)
		{
			return false;
		}
		JClave = Con[0];
		Jugando = N(1, 480);
		JBlindado = N(2, 0) > 0;
		JPaso = -1;
		JAyudas = 0;
		return true;
	}
	if (Orden == TEXT("lleva"))                  // clave de lugares.csv: el jugador, a pie, a ese lugar
	{
		const ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
		const ALatinaSurMisiones::FLugar* L = E && Con.Num() ? E->Lugar(Con[0]) : nullptr;
		if (J && L)
		{
			J->Lleva(L->Donde, N(1, L->Hacia));
		}
		return J && L;
	}
	if (Orden == TEXT("intocable"))              // 1: no le hacen daño; 0: como siempre
	{
		ALatinaSurPersonaje* P = Cast<ALatinaSurPersonaje>(M->GetPawn());
		if (P)
		{
			P->bIntocable = N(0, 1) > 0;
		}
		return P != nullptr;
	}
	if (Orden == TEXT("interfaz"))               // 0 la esconde, con los letreros de encargo
	{
		if (ALatinaSurHUD* H = M->GetHUD<ALatinaSurHUD>())
		{
			H->bOculta = N(0) <= 0;
		}
		return true;
	}
	if (Orden == TEXT("cuenta"))                 // apunta cómo van el tráfico, el metro, la policía, el coche, la avioneta y el encargo
	{
		if (const ALatinaSurMetro* T = ALatinaSurMetro::Del(GetWorld()))
		{
			Apunta(T->Cuenta() + FString::Printf(TEXT("; va en el %d"), T->Lleva(Cast<ACharacter>(M->GetPawn()))));
		}
		if (const ALatinaSurTrafico* T = ALatinaSurTrafico::Del(GetWorld()))
		{
			Apunta(FString::Printf(TEXT("trafico: %d en marcha, %d atascados, %d retirados, %.2f km, %d roces"), T->EnMarcha(), T->Atascados(), T->Retirados, T->Kilometros, T->Roces));
		}
		if (const ALatinaSurPolicia* P = ALatinaSurPolicia::Del(GetWorld()))
		{
			Apunta(FString::Printf(TEXT("policia: nivel %d, %d patrullas, %d agentes, ve: %d, escape %.2f, detencion %.2f"), P->Nivel(), P->LasPatrullas().Num(), P->LosAgentes().Num(), P->TeVen(), P->Escape(), P->Detencion()));
		}
		if (const ALatinaSurCoche* C = Cast<ALatinaSurCoche>(M->GetPawn()))
		{
			Apunta(FString::Printf(TEXT("coche: %s, %.0f km/h, %.0f m, vida %.0f, %d golpes, en %s"), *C->Ficha().Nombre, C->KmH(), C->Metros, C->Vida, C->Golpes, *C->GetActorLocation().ToCompactString()));
		}
		if (const ALatinaSurAvion* A = Cast<ALatinaSurAvion>(M->GetPawn()))
		{
			Apunta(FString::Printf(TEXT("avioneta: %.0f km/h, a %.0f m del suelo, gas %.2f, en tierra %d, perdida %d, %d despegues, %d aterrizajes, %.0f m, vida %.0f, giro %s, en %s"), A->KmH(), A->Altura(), A->Gas, A->EnTierra(), A->EnPerdida(), A->Despegues, A->Aterrizajes, A->Metros, A->Vida, *A->GetActorRotation().ToCompactString(), *A->GetActorLocation().ToCompactString()));
		}
		if (Yo)
		{
			Apunta(FString::Printf(TEXT("persona: vida %.0f, aliento %.0f, arma %d (%d y %d), %d disparos, %d aciertos, dinero %d, en %s"), Yo->Vida, Yo->Aliento, Yo->Armas->Cual, Yo->Armas->EnCargador[Yo->Armas->Cual], Yo->Armas->Balas[Yo->Armas->Cual], Yo->Armas->Disparos, Yo->Armas->Aciertos, ULatinaSurPartida::Dame(this)->Estado().Dinero, *Yo->GetActorLocation().ToCompactString()));
		}
		if (const ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld()); E && E->EnMarcha())
		{
			Apunta(FString::Printf(TEXT("encargo: %s, paso %d: %s"), ALatinaSurMisiones::Historia()[E->Cual].Clave, E->Paso + 1, *E->Objetivo()));
		}
		return true;
	}
	if (Orden == TEXT("bici") || Orden == TEXT("moto"))     // x y z giro ["carril"]: pone una ahí, o en el carril más cercano, con el jugador montado
	{
		ACharacter* Q = Cast<ACharacter>(M->GetPawn());
		UClass* Clase = Orden == TEXT("moto") ? ALatinaSurMoto::StaticClass() : ALatinaSurBici::StaticClass();
		FVector Donde(N(0), N(1), N(2));
		float Hacia = N(3), S = 0;
		const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
		if (Red && Con.IsValidIndex(4) && Con[4] == TEXT("carril"))
		{
			FVector F = FVector::ForwardVector;
			const int32 L = Red->Cercano(Donde, 9000, &S);
			Donde = L == INDEX_NONE ? Donde : Red->En(L, S, &F);
			Hacia = F.Rotation().Yaw;
		}
		ALatinaSurBici* B = Q ? GetWorld()->SpawnActor<ALatinaSurBici>(Clase, Donde + FVector(0, 0, 60), FRotator(0, Hacia, 0)) : nullptr;
		return B && B->Monta(Q);
	}
	if (Orden == TEXT("pide"))                   // giro pedal [esprinta]
	{
		if (ALatinaSurBici* B = Bici())
		{
			B->Quiere = FVector2D(N(0), N(1));
			B->bEsprinta = N(2) > 0;
			return true;
		}
		return false;
	}
	if (Orden == TEXT("salta"))
	{
		if (ALatinaSurBici* B = Bici())
		{
			B->Salta();
			return B->EnElAire();
		}
		return false;
	}
	if (Orden == TEXT("sigue"))                  // linea velocidad: la bici va sola por una de las líneas de bicis_lineas.csv
	{
		ALatinaSurBici* B = Bici();
		const TArray<FVector>* L = Modo && Con.Num() ? Modo->Lineas.Find(Con[0]) : nullptr;
		if (B && L)
		{
			B->Pilota(*L, N(1, 450), nullptr);
			return true;
		}
		return false;
	}
	if (Orden == TEXT("suelta"))
	{
		if (ALatinaSurBici* B = Bici())
		{
			B->Pilota({}, 0, nullptr);
			return true;
		}
		return false;
	}
	if (Orden == TEXT("mide"))                   // nombre segundos
	{
		Midiendo = Con.Num() ? Con[0] : TEXT("?");
		Medida = N(1, 5);
		return true;
	}
	if (Orden == TEXT("apunta"))
	{
		if (const ALatinaSurBici* B = Bici())
		{
			Apunta(FString::Printf(TEXT("bici: %.0f m, %d vuelos, %d golpes, %.0f km/h, en %s"), B->Metros, B->Vuelos, B->Golpes, B->KmH(), *B->GetActorLocation().ToCompactString()));
		}
		else if (const APawn* Q = M->GetPawn())
		{
			const ALatinaSurPersonaje* P = Cast<ALatinaSurPersonaje>(Q);
			Apunta(FString::Printf(TEXT("a pie en %s; detrás de él, para la cámara: %s"), *Q->GetActorLocation().ToCompactString(), P ? *P->QueTapaLaCamara() : TEXT("?")));
		}
		for (TActorIterator<ALatinaSurGente> It(GetWorld()); It; ++It)
		{
			Apunta(FString::Printf(TEXT("vecinos en escena: %d, trabados: %d"), It->EnEscena(), It->Trabados));
		}
		return true;
	}
	return Orden == TEXT("espera");
}
