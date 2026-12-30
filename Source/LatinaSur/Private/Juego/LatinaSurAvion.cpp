#include "Juego/LatinaSurAvion.h"

#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/OverlapResult.h"
#include "Engine/World.h"
#include "EnhancedInputComponent.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputActionValue.h"
#include "Juego/LatinaSurControles.h"
#include "Juego/LatinaSurEfectos.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurSonido.h"

const TArray<FLatinaSurAvioneta>& ALatinaSurAvion::Fichas()
{
	static const TArray<FLatinaSurAvioneta> Lista = {
		{TEXT("cierzo"), TEXT("Cierzo 2, de escuela"), 780, 1060, 262, 8, 128, 118, 152, 520, 5600, 2150, 70, 34, 0},
		{TEXT("alcotan"), TEXT("Alcotán, acrobática"), 660, 780, 268, 6, 122, 112, -330, 900, 8600, 2700, 165, 62, 9},
		{TEXT("vencejo"), TEXT("Vencejo, biplano"), 640, 820, 232, 12, 142, 92, -318, 640, 5400, 1900, 100, 46, 11},
	};
	return Lista;
}

ALatinaSurAvion::ALatinaSurAvion()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	Caja = CreateDefaultSubobject<UBoxComponent>(TEXT("Caja"));
	Caja->SetCollisionProfileName(TEXT("Vehicle"));
	Caja->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	SetRootComponent(Caja);
	auto Pieza = [this](const TCHAR* Nombre)
	{
		UStaticMeshComponent* M = CreateDefaultSubobject<UStaticMeshComponent>(Nombre);
		M->SetupAttachment(Caja);
		M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		return M;
	};
	Cuerpo = Pieza(TEXT("Cuerpo"));
	Helice = Pieza(TEXT("Helice"));
	Disco = Pieza(TEXT("Disco"));
	Disco->SetCastShadow(false);
	Disco->SetVisibility(false);
	Brazo = CreateDefaultSubobject<USpringArmComponent>(TEXT("Brazo"));
	Brazo->SetupAttachment(Caja);
	Brazo->TargetArmLength = 1250;
	Brazo->SocketOffset = FVector(0, 0, 230);
	Brazo->bUsePawnControlRotation = true;
	Brazo->bEnableCameraLag = false;
	Brazo->bEnableCameraRotationLag = true;
	Brazo->CameraRotationLagSpeed = 9;
	Brazo->ProbeSize = 20;
	Camara = CreateDefaultSubobject<UCameraComponent>(TEXT("Camara"));
	Camara->SetupAttachment(Brazo, USpringArmComponent::SocketName);
	Camara->FieldOfView = 80;
	bUseControllerRotationYaw = false;
}

ALatinaSurAvion* ALatinaSurAvion::Crea(UWorld* Mundo, int32 Cual, const FVector& Suelo, float Hacia)
{
	if (!Mundo || !Fichas().IsValidIndex(Cual))
	{
		return nullptr;
	}
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	const FLatinaSurAvioneta& F = Fichas()[Cual];
	ALatinaSurAvion* A = Mundo->SpawnActor<ALatinaSurAvion>(Suelo + FVector(0, 0, F.Pata), FRotator(F.Reposo, Hacia, 0), P);
	if (A)
	{
		A->Modelo = Cual;
		A->Viste();
	}
	return A;
}

void ALatinaSurAvion::Viste()
{
	const FLatinaSurAvioneta& F = Ficha();
	auto Malla = [&F](const TCHAR* Que) { return LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Modelos/SM_avion_%s%s"), F.Nombre, Que), nullptr, LOAD_NoWarn | LOAD_Quiet); };
	Caja->SetBoxExtent(FVector(F.Largo * .42f, 52, 58));
	Cuerpo->SetStaticMesh(Malla(TEXT("")));
	Cuerpo->SetRelativeLocation(FVector(0, 0, -F.Pata));       // el modelo tiene el origen en el suelo, bajo el centro, y va nivelado
	Helice->SetStaticMesh(Malla(TEXT("_helice")));
	Helice->SetRelativeLocation(FVector(F.Morro, 0, F.Eje));
	Disco->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/LatinaSur/Generado/Modelos/SM_disco_helice"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	Disco->SetRelativeLocation(FVector(F.Morro + 4, 0, F.Eje));
}

void ALatinaSurAvion::Pasea(const TArray<FVector>& Puntos, float Velocidad)
{
	Ronda = Puntos;
	VRonda = Velocidad;
	bVuela = true;
	bApoya = false;
	Gas = .7f;
	EnRonda = FMath::FRandRange(0.f, float(FMath::Max(1, Puntos.Num())));
}

float ALatinaSurAvion::TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con)
{
	Vida -= Cuanto * .5f;
	if (Vida <= 0 && !bRoto)
	{
		Estrella(GetActorLocation());
	}
	return Cuanto;
}

/** Se acabó la avioneta: fuego, humo y el piloto al ambulatorio. */
void ALatinaSurAvion::Estrella(const FVector& Donde)
{
	bRoto = true;
	V = FVector::ZeroVector;
	Gas = 0;
	Ronda.Reset();
	if (ALatinaSurEfectos* E = ALatinaSurEfectos::Del(GetWorld()))
	{
		E->Revienta(Donde, this);
	}
	Helice->SetVisibility(false);
	Disco->SetVisibility(false);
	if (ACharacter* Quien = Dentro)
	{
		ALatinaSurMando* Mando = Cast<ALatinaSurMando>(GetController());
		Baja(true);
		if (ALatinaSurPersonaje* P = Cast<ALatinaSurPersonaje>(Quien))
		{
			P->Vida = 0;
		}
		if (Mando)
		{
			Mando->Herido();
		}
	}
	SetLifeSpan(45);
}

/** Fuerzas en el aire. Todo por kilo: aceleraciones en cm/s2. */
void ALatinaSurAvion::Vuela(float Delta)
{
	const FLatinaSurAvioneta& F = Ficha();
	const FQuat Q = GetActorQuat();
	const FVector Frente = Q.GetForwardVector(), Derecha = Q.GetRightVector(), Arriba = Q.GetUpVector();
	const double Rapidez = V.Size(), Delante = FMath::Max(1.0, FVector::DotProduct(V, Frente));
	const double Tope = F.Crucero, Kd = F.Empuje * .45 / (Tope * Tope);
	const double Ataque = FMath::RadiansToDegrees(FMath::Atan2(-FVector::DotProduct(V, Arriba), Delante));
	// Coeficiente de sustentación: crece con el ángulo hasta 15 grados y luego se cae
	const double Cz = Ataque < 15 ? FMath::Clamp(.32 + Ataque * .074, -.9, 1.43) : FMath::Max(.45, 1.43 - (Ataque - 15) * .075);
	bPierde = !bApoya && (Ataque > 16 || Rapidez < F.Perdida * .82f);
	const double Kl = 980.0 / (1.43 * FMath::Square(double(F.Perdida)));
	const FVector Va = Rapidez > 1 ? V / Rapidez : Frente;
	const FVector Sustenta = (Arriba - Va * FVector::DotProduct(Arriba, Va)).GetSafeNormal() * FMath::Min(Kl * Rapidez * Rapidez * Cz, 980.0 * 6);
	FVector A = Frente * (F.Empuje * Gas * FMath::Max(0.0, 1 - .55 * FMath::Square(Delante / Tope)));
	A += Sustenta;
	A -= Va * (Kd * Rapidez * Rapidez * (1 + .35 * Cz * Cz));
	A -= Derecha * (FVector::DotProduct(V, Derecha) * FMath::Min(3.2, Rapidez * .0011));       // el fuselaje no deja ir de lado
	A.Z -= 980;
	V += A * Delta;
	V = V.GetClampedToMaxSize(Tope * 1.45);
}

/** En el suelo: patas, frenos y dirección. */
void ALatinaSurAvion::Rueda(float Delta)
{
	const FLatinaSurAvioneta& F = Ficha();
	const FQuat Q = GetActorQuat();
	const FVector C = GetActorLocation();
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurPatas), false, this);
	if (Dentro)
	{
		Sin.AddIgnoredActor(Dentro);
	}
	const FVector Abajo = -Q.GetUpVector();
	FHitResult Toca;
	SobreSuelo = GetWorld()->LineTraceSingleByChannel(Toca, C, C - FVector(0, 0, 200000), ECC_Visibility, Sin) ? FMath::Max(0.0, Toca.Distance - F.Pata) : 200000;
	// Tres apoyos: las dos ruedas y la del morro o la de cola
	const FRotator Hacia(0, Q.Rotator().Yaw, 0);
	const float Rep = FMath::DegreesToRadians(F.Reposo);
	const FVector P[3] = {FVector(F.Rueda > 0 ? -28 : 58, -F.Via, 0), FVector(F.Rueda > 0 ? -28 : 58, F.Via, 0), FVector(F.Rueda, 0, 0)};
	double Alza = -1e9;
	int32 Tocan = 0;
	FVector S[3];
	for (int32 k = 0; k < 3; ++k)
	{
		const FVector Pata = C + Q.RotateVector(P[k] + FVector(0, 0, -F.Pata + (k == 2 && F.Rueda < 0 ? FMath::Tan(Rep) * -F.Rueda : 0)));
		S[k] = Pata;
		if (GetWorld()->SweepSingleByChannel(Toca, Pata + FVector(0, 0, 150), Pata - FVector(0, 0, 60), FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(8), Sin) && !Toca.bStartPenetrating)
		{
			S[k].Z = Toca.ImpactPoint.Z;
			if (Pata.Z <= Toca.ImpactPoint.Z + 6)
			{
				++Tocan;
				Alza = FMath::Max(Alza, Toca.ImpactPoint.Z - Pata.Z);
			}
		}
	}
	const bool bAntes = bApoya;
	bApoya = Tocan > 0 && V.Z < 160;
	if (!bApoya)
	{
		EnAire += Delta;
		Despegues += EnAire > 1 && EnAire - Delta <= 1;            // un bote en la carrera no es un despegue
		return;
	}
	if (!bAntes)
	{
		const float Cae = float(-V.Z), Ladeo = FMath::Abs(Q.Rotator().Roll);
		if (Cae > 900 || Ladeo > 38 || Q.Rotator().Pitch < -22)
		{
			Estrella(C);
			return;
		}
		Vida -= FMath::Max(0.f, Cae - 350) * .06f;
		Tiembla.X = FMath::Min(1.f, Cae / 500);
		if (EnAire > 4)
		{
			++Aterrizajes;
		}
		EnAire = 0;
		ULatinaSurSonido::Suena(this, TEXT("ruedas"), C, FMath::Clamp(Cae / 400, .3f, 1.f));
	}
	V.Z = FMath::Max(V.Z, 0);
	if (Alza > 0)
	{
		AddActorWorldOffset(FVector(0, 0, FMath::Min(Alza, 40.)), false, nullptr, ETeleportType::TeleportPhysics);
	}
	// Se posa sobre el terreno poco a poco, y con velocidad deja levantar el morro
	const FVector Eje = F.Rueda > 0 ? S[2] - (S[0] + S[1]) / 2 : (S[0] + S[1]) / 2 - S[2];
	const double Rapidez = V.Size2D();
	const float Aire = FMath::Clamp(float(Rapidez / F.Perdida), 0.f, 1.3f);
	FRotator R = Q.Rotator();
	const float Plano = float(FMath::RadiansToDegrees(FMath::Atan2(Eje.Z, Eje.Size2D())));
	const float Descansa = Plano + F.Reposo * (1 - FMath::SmoothStep(.35f, .75f, Aire));
	const float Tira = bDirecto ? FMath::Max(0.f, float(Palanca.Y)) : Dentro && GetController() ? FMath::Clamp((FRotator::NormalizeAxis(GetController()->GetControlRotation().Pitch) + 6) / 12, 0.f, 1.f) : 0.f;
	// Con velocidad de sobra y gas, se va al aire sola
	const float Quiere = Descansa + FMath::Max(Tira * 11 * FMath::SmoothStep(.55f, 1.f, Aire), Gas > .5f ? 9.5f * FMath::SmoothStep(1.f, 1.18f, Aire) : 0.f);
	R.Pitch = FMath::FInterpTo(R.Pitch, Quiere, Delta, 3.5f);
	const FVector Trans = S[1] - S[0];
	R.Roll = FMath::FInterpTo(R.Roll, -float(FMath::RadiansToDegrees(FMath::Atan2(Trans.Z, Trans.Size2D()))), Delta, 6);
	Gira = FMath::FInterpTo(Gira, float(Palanca.X), Delta, 3);
	R.Yaw += Gira * FMath::Clamp(float(Rapidez) * .07f, 0.f, 42.f) * (1 - .72f * FMath::Clamp(Aire, 0.f, 1.f)) * Delta;
	SetActorRotation(R, ETeleportType::TeleportPhysics);
	// Rozamiento: poco rodando, mucho frenando, y casi nada de lado
	const FVector Fr = FRotator(0, R.Yaw, 0).Vector(), De = FRotator(0, R.Yaw + 90, 0).Vector();
	double Largo = FVector::DotProduct(V, Fr);
	const double Lado = FVector::DotProduct(V, De), Roza = (bFrena ? 520 : Gas < .04f ? 90 : 22) * Delta;
	Largo = FMath::Abs(Largo) < Roza && Gas < .1f ? 0 : Largo - FMath::Sign(Largo) * Roza;
	V = Fr * Largo + De * (Lado * FMath::Exp(-6 * Delta)) + FVector(0, 0, V.Z);
}

void ALatinaSurAvion::Tick(float Delta)
{
	Super::Tick(Delta);
	Delta = FMath::Min(Delta, .05f);
	const FLatinaSurAvioneta& F = Ficha();
	// La hélice: a pocas vueltas se ven las palas; a muchas, un disco
	const float Vueltas = bRoto ? 0 : (Dentro || !Ronda.IsEmpty()) ? .25f + Gas * .75f : FMath::Max(0.f, Gas);
	Helice->AddLocalRotation(FRotator(0, 0, Vueltas * 3300 * Delta));
	const bool bDisco = Vueltas > .3f;
	if (Disco->IsVisible() != bDisco)
	{
		Disco->SetVisibility(bDisco);
	}
	if ((Dentro || !Ronda.IsEmpty()) && !Ruido)
	{
		Ruido = ULatinaSurSonido::Pega(Caja, TEXT("motor_avion"), .8f, 45000);
	}
	if (Ruido)
	{
		Ruido->SetPitchMultiplier(.62f + .62f * Vueltas);
		Ruido->SetVolumeMultiplier(ULatinaSurSonido::General * (Vueltas > .02f ? .35f + .55f * Vueltas : 0));
	}
	if (bRoto)
	{
		if (ALatinaSurEfectos* E = ALatinaSurEfectos::Del(GetWorld()); E && FMath::FRand() < Delta * 9)
		{
			E->Humo(GetActorLocation() + FMath::VRand() * 120, 160, .9f);
		}
		return;
	}
	if (Ronda.Num() > 3)
	{
		// Vuelta de aeródromo: curva suave por los puntos, ladeándose según gira
		const int32 N = Ronda.Num();
		auto P = [this, N](int32 k) { return Ronda[((k % N) + N) % N]; };
		auto Curva = [&P](float T)
		{
			const int32 k = FMath::FloorToInt32(T);
			const double u = T - k;
			const FVector A = P(k - 1), B = P(k), C = P(k + 1), D = P(k + 2);
			return .5 * (2 * B + (C - A) * u + (2 * A - 5 * B + 4 * C - D) * u * u + (3 * B - A - 3 * C + D) * u * u * u);
		};
		const FVector Aqui = Curva(EnRonda), Luego = Curva(EnRonda + .02f);
		const double Paso = FMath::Max(1.0, FVector::Dist(Aqui, Luego) / .02);
		EnRonda = FMath::Fmod(EnRonda + float(VRonda * Delta / Paso), float(N));
		const FVector Va = (Luego - Aqui).GetSafeNormal(), Ira = (Curva(EnRonda + .22f) - Curva(EnRonda + .2f)).GetSafeNormal();
		const float Giro = FMath::FindDeltaAngleDegrees(float(Va.Rotation().Yaw), float(Ira.Rotation().Yaw));
		const FRotator R(Va.Rotation().Pitch + 2, Va.Rotation().Yaw, FMath::Clamp(Giro * 1.5f, -42.f, 42.f));
		V = Va * VRonda;
		SetActorLocationAndRotation(Aqui, FMath::RInterpTo(GetActorRotation(), R, Delta, 2.5f), false, nullptr, ETeleportType::TeleportPhysics);
		return;
	}
	if (!Dentro && bApoya && V.IsNearlyZero(5))
	{
		Gas = FMath::Max(0.f, Gas - Delta * .4f);
		return;
	}
	Gas = FMath::Clamp(Gas + Sube * Delta * .55f, 0.f, 1.f);
	if (!Dentro)
	{
		Gas = FMath::Max(0.f, Gas - Delta * .3f);
		bFrena = true;
	}
	SinRaton += Delta;
	Vuela(Delta);
	Rueda(Delta);
	if (bRoto)
	{
		return;
	}
	if (!bApoya)
	{
		// Los mandos: con el ratón se señala hacia dónde ir; con el mando, la palanca va directa
		const FRotator R = GetActorRotation();
		const float Mandan = FMath::Clamp(float(V.Size() / F.Perdida) - .25f, .08f, 1.15f) * (bPierde ? .45f : 1.f);
		float Ala = float(Palanca.X), Morro = float(Palanca.Y), Pie = 0;
		if (Dentro && GetController() && !bDirecto)
		{
			FRotator Mira = GetController()->GetControlRotation();
			Mira.Pitch = FRotator::NormalizeAxis(Mira.Pitch) + 6;                // la cámara va por encima y mira un poco hacia abajo
			if (EnAire < 3.5f && Gas > .5f)
			{
				Mira.Pitch = FMath::Max(Mira.Pitch, 7.0);                         // recién despegada no se va contra el suelo
			}
			else if (SobreSuelo < 700 && Gas < .4f && V.Z < 0)
			{
				Mira.Pitch = FMath::Max(Mira.Pitch, 3.5 - SobreSuelo * .006);     // recogida al aterrizar
			}
			// Si se mira hacia atrás, vira hacia ese lado sin picar: el blanco siempre queda por delante
			const float MiraYaw = FMath::FindDeltaAngleDegrees(R.Yaw, Mira.Yaw);
			const FVector Quiere = GetActorQuat().UnrotateVector(FRotator(Mira.Pitch, R.Yaw + FMath::Clamp(MiraYaw, -60.f, 60.f), 0).Vector());
			const float Lado = FMath::RadiansToDegrees(FMath::Atan2(float(Quiere.Y), FMath::Max(.05f, float(Quiere.X))));
			const float Alto = FMath::RadiansToDegrees(FMath::Atan2(float(Quiere.Z), FMath::Max(.05f, float(Quiere.X))));
			const float Ladeo = FMath::Clamp(MiraYaw * 2.1f, -62.f, 62.f);
			if (FMath::Abs(Palanca.X) < .1f)
			{
				Ala = FMath::Clamp((Ladeo - R.Roll) / 26, -1.f, 1.f);
			}
			Morro = FMath::Clamp(Alto / 11 + FMath::Abs(Ala) * .0f + FMath::Abs(FMath::Sin(FMath::DegreesToRadians(R.Roll))) * FMath::Min(1.f, FMath::Abs(MiraYaw) / 12), -1.f, 1.f);
			Pie = FMath::Clamp(Lado / 24, -1.f, 1.f);
		}
		FRotator Da(Morro * F.Cabeceo * Mandan * Delta, Pie * F.Cabeceo * .3f * Mandan * Delta, Ala * F.Alabeo * Mandan * Delta);
		if (bPierde)
		{
			Da.Pitch -= 26 * Delta;                  // en pérdida el morro cae solo
			Da.Roll += FMath::Sin(GetWorld()->GetTimeSeconds() * 5) * 14 * Delta;
		}
		FQuat Q = GetActorQuat() * Da.Quaternion();
		// La cola pone el morro hacia donde se avanza, y al ladearse la avioneta gira
		if (V.Size() > 600)
		{
			const FVector Fr = Q.GetForwardVector(), Va = V.GetSafeNormal();
			const FVector Lateral = Q.GetRightVector() * FVector::DotProduct(Va, Q.GetRightVector());
			Q = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Fr, (Fr + Lateral).GetSafeNormal()), FMath::Min(1.f, 2.2f * Delta)) * Q;
		}
		SetActorRotation(Q, ETeleportType::TeleportPhysics);
	}
	const FVector Antes = GetActorLocation();
	FHitResult Toca;
	SetActorLocation(Antes + V * Delta, true, &Toca, ETeleportType::TeleportPhysics);
	Metros += V.Size() * Delta * .01;
	const FVector C = GetActorLocation();
	bool bGolpe = false;
	FVector Punto = C;
	if (Toca.bBlockingHit && !Toca.bStartPenetrating)
	{
		const double Contra = -FVector::DotProduct(V, Toca.ImpactNormal);
		bGolpe = Contra > 650;
		Punto = Toca.ImpactPoint;
		V -= Toca.ImpactNormal * FVector::DotProduct(V, Toca.ImpactNormal) * 1.15;
		Vida -= FMath::Max(0.f, float(Contra) - 200) * .08f;
	}
	else if (Toca.bStartPenetrating)
	{
		SetActorLocation(Antes + V * Delta + Toca.Normal * 6, false, nullptr, ETeleportType::TeleportPhysics);
	}
	if (V.Size() > 900)
	{
		// Las alas también chocan
		TArray<FOverlapResult> Otros;
		FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurAlas), false, this);
		if (Dentro)
		{
			Sin.AddIgnoredActor(Dentro);
		}
		if (GetWorld()->OverlapMultiByObjectType(Otros, C + GetActorUpVector() * (Modelo == 0 ? 70 : 0), GetActorQuat(), FCollisionObjectQueryParams(ECC_TO_BITFIELD(ECC_WorldStatic) | ECC_TO_BITFIELD(ECC_Vehicle)), FCollisionShape::MakeBox(FVector(45, F.Ancho * .46f, 8)), Sin))
		{
			bGolpe = true;
		}
	}
	if (bGolpe || Vida <= 0)
	{
		Estrella(Punto);
		return;
	}
	// Aguas, tejados y demás ya chocan; por encima de 1.500 m el motor no da más
	if (C.Z > 160000)
	{
		V.Z = FMath::Min(V.Z, 0);
	}
	const bool bLejos = FMath::Abs(C.X) > 420000 || C.Y > 430000 || C.Y < -330000;
	if (bLejos && Dentro)
	{
		// Fuera del mapa: la avioneta vira sola hacia el barrio
		if (AController* M = GetController())
		{
			FRotator R = M->GetControlRotation();
			R.Yaw = FMath::RInterpTo(R, FRotator(R.Pitch, (FVector(0, 80000, 0) - C).Rotation().Yaw, 0), Delta, 1.4f).Yaw;
			M->SetControlRotation(R);
		}
		if (ALatinaSurMando* M = Cast<ALatinaSurMando>(GetController()); M && M->QuedaAviso <= 0)
		{
			M->Avisa(TEXT("Hasta aquí llega el mapa: la torre te manda volver"), 4);
		}
	}
	Camara->SetFieldOfView(FMath::FInterpTo(Camara->FieldOfView, 78 + 14 * FMath::Clamp(float(V.Size() / F.Crucero), 0.f, 1.2f), Delta, 2));
}

bool ALatinaSurAvion::Monta(ACharacter* Quien)
{
	AController* Mando = Quien ? Quien->GetController() : nullptr;
	if (!Mando || !EstaLibre())
	{
		return false;
	}
	Dentro = Quien;
	Metros = 0;
	bFrena = false;
	Sube = 0;
	Palanca = FVector2D::ZeroVector;
	Quien->GetCharacterMovement()->StopMovementImmediately();
	Quien->GetCharacterMovement()->DisableMovement();
	Quien->SetActorEnableCollision(false);
	Quien->SetActorHiddenInGame(true);
	Quien->AttachToActor(this, FAttachmentTransformRules::SnapToTargetNotIncludingScale);
	Mando->Possess(this);
	Mando->SetControlRotation(FRotator(-7, GetActorRotation().Yaw, 0));
	return true;
}

bool ALatinaSurAvion::Baja(bool bALaFuerza)
{
	ACharacter* Quien = Dentro;
	AController* Mando = GetController();
	const bool bAlto = SobreSuelo > 3000 && !bRoto;
	if (!Quien || !Mando || (!bALaFuerza && !bAlto && V.Size() > 500))
	{
		return false;
	}
	Dentro = nullptr;
	Palanca = FVector2D::ZeroVector;
	Sube = 0;
	const FRotator Hacia(0, GetActorRotation().Yaw, 0);
	const float Alto = Quien->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	FVector Donde = GetActorLocation() + GetActorQuat().RotateVector(FVector(-60, -190, 0));
	if (!bAlto)
	{
		FHitResult Toca;
		FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurBajaAvion), false, this);
		Sin.AddIgnoredActor(Quien);
		if (GetWorld()->LineTraceSingleByChannel(Toca, Donde + FVector(0, 0, 200), Donde - FVector(0, 0, 900), ECC_Visibility, Sin))
		{
			Donde = Toca.ImpactPoint + FVector(0, 0, Alto + 3);
		}
	}
	Quien->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	Quien->SetActorLocationAndRotation(Donde, Hacia, false, nullptr, ETeleportType::TeleportPhysics);
	Quien->SetActorHiddenInGame(false);
	Quien->SetActorEnableCollision(true);
	Quien->GetCharacterMovement()->SetMovementMode(bAlto ? MOVE_Falling : MOVE_Walking);
	Mando->Possess(Quien);
	Mando->SetControlRotation(FRotator(-10, Hacia.Yaw, 0));
	if (ALatinaSurPersonaje* P = Cast<ALatinaSurPersonaje>(Quien); P && bAlto && !bALaFuerza)
	{
		P->AbreParacaidas(V * .5);
	}
	return true;
}

void ALatinaSurAvion::SetupPlayerInputComponent(UInputComponent* Entrada)
{
	Super::SetupPlayerInputComponent(Entrada);
	const ULatinaSurControles* C = ULatinaSurControles::Dame();
	UEnhancedInputComponent* E = CastChecked<UEnhancedInputComponent>(Entrada);
	E->BindActionValueLambda(C->Mover, ETriggerEvent::Triggered, [this](const FInputActionValue& Valor)
	{
		const FVector2D Eje = Valor.Get<FVector2D>();
		Palanca.X = Eje.X;
		const APlayerController* M = GetController<APlayerController>();
		const float Y = M ? M->GetInputAnalogKeyState(EKeys::Gamepad_LeftY) : 0;
		bDirecto = FMath::Abs(Y) > .1f || (bDirecto && FMath::Abs(M ? M->GetInputAnalogKeyState(EKeys::Gamepad_LeftX) : 0) > .1f);
		if (bDirecto)
		{
			Palanca.Y = -Eje.Y;                      // palanca atrás, morro arriba
		}
		else
		{
			Sube = float(Eje.Y);
		}
	});
	E->BindActionValueLambda(C->Mover, ETriggerEvent::Completed, [this](const FInputActionValue&) { Palanca = FVector2D::ZeroVector; Sube = 0; });
	E->BindActionValueLambda(C->Gas, ETriggerEvent::Triggered, [this](const FInputActionValue& Valor) { Sube = Valor.Get<float>(); });
	E->BindActionValueLambda(C->Gas, ETriggerEvent::Completed, [this](const FInputActionValue&) { Sube = 0; });
	E->BindActionValueLambda(C->Mirar, ETriggerEvent::Triggered, [this](const FInputActionValue& Valor)
	{
		const FVector2D Eje = Valor.Get<FVector2D>();
		AddControllerYawInput(Eje.X);
		AddControllerPitchInput(Eje.Y);
		SinRaton = 0;
		bDirecto = false;
	});
	E->BindActionValueLambda(C->Saltar, ETriggerEvent::Started, [this](const FInputActionValue&) { bFrena = true; });
	E->BindActionValueLambda(C->Saltar, ETriggerEvent::Completed, [this](const FInputActionValue&) { bFrena = false; });
	E->BindActionValueLambda(C->Usar, ETriggerEvent::Started, [this](const FInputActionValue&) { Baja(); });
	C->Comunes(E, this);
}

void ALatinaSurAvion::PawnClientRestart()
{
	Super::PawnClientRestart();
	ULatinaSurControles::Dame()->Activa(GetController());
}
