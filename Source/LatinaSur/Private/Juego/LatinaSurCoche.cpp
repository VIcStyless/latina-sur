#include "Juego/LatinaSurCoche.h"

#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "CollisionQueryParams.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EnhancedInputComponent.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputActionValue.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurControles.h"
#include "Juego/LatinaSurEfectos.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurSonido.h"
#include "Juego/LatinaSurTrafico.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PhysicalMaterials/PhysicalMaterial.h"

namespace
{
	constexpr float G = 980.f;
	constexpr float Encoge = 11.f, Estira = 13.f;   // recorrido de la suspensión, cm
	constexpr float Bola = 15.f;                    // con lo que cada rueda tantea el suelo

	UStaticMesh* Malla(const FString& Nombre)
	{
		return LoadObject<UStaticMesh>(nullptr, *(TEXT("/Game/LatinaSur/Generado/Modelos/SM_") + Nombre));
	}
}

const TArray<FLatinaSurFicha>& ALatinaSurCoche::Fichas()
{
	static TArray<FLatinaSurFicha> Todas;
	if (Todas.IsEmpty())
	{
		TArray<FString> Filas;
		FFileHelper::LoadFileToStringArray(Filas, *(FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos/coches.csv")));
		for (const FString& Fila : Filas)
		{
			TArray<FString> V;
			if (Fila.ParseIntoArray(V, TEXT(";")) == 7)
			{
				FLatinaSurFicha F;
				F.Nombre = V[0];
				F.Largo = FCString::Atof(*V[1]);
				F.Ancho = FCString::Atof(*V[2]);
				F.EjeDel = FCString::Atof(*V[3]);
				F.EjeTras = FCString::Atof(*V[4]);
				F.Via = FCString::Atof(*V[5]);
				F.Rueda = FCString::Atof(*V[6]);
				Todas.Add(F);
			}
		}
		// Rótulo, alto (cm), masa (kg), potencia (kW), punta (km/h), agarre, dureza (Hz), tracción y si se pinta. Marcas inventadas
		auto Pon = [](const TCHAR* Nombre, const TCHAR* Rotulo, float Alto, float Masa, float Kw, float Tope, float Agarre, float Dureza, int32 Tira, bool bColor)
		{
			if (FLatinaSurFicha* F = Todas.FindByPredicate([Nombre](const FLatinaSurFicha& X) { return X.Nombre == Nombre; }))
			{
				F->Rotulo = Rotulo;
				F->Alto = Alto;
				F->Masa = Masa;
				F->Potencia = Kw;
				F->Tope = Tope;
				F->Agarre = Agarre;
				F->Dureza = Dureza;
				F->Tira = Tira;
				F->bColor = bColor;
			}
		};
		Pon(TEXT("utilitario"), TEXT("Rivas Tejo"), 148, 1060, 78, 178, 1.00f, 1.75f, 0, true);
		Pon(TEXT("berlina"), TEXT("Montalvo Vega"), 145, 1420, 150, 225, 1.10f, 1.65f, 1, true);
		Pon(TEXT("todocamino"), TEXT("Montalvo Cazorla"), 164, 1620, 135, 195, 1.02f, 1.55f, 2, true);
		Pon(TEXT("furgoneta"), TEXT("Rivas Porta"), 190, 1750, 98, 160, .92f, 1.55f, 0, true);
		Pon(TEXT("taxi"), TEXT("Montalvo Vega Taxi"), 145, 1460, 110, 195, 1.05f, 1.6f, 1, false);
		Pon(TEXT("patrulla"), TEXT("Montalvo Vega Patrulla"), 145, 1500, 205, 240, 1.18f, 1.8f, 2, false);
		Pon(TEXT("autobus"), TEXT("Urbano 12"), 308, 11500, 230, 90, .80f, 1.2f, 1, false);
	}
	return Todas;
}

int32 ALatinaSurCoche::Cual(const FString& Nombre)
{
	return FMath::Max(0, Fichas().IndexOfByPredicate([&](const FLatinaSurFicha& F) { return F.Nombre == Nombre; }));
}

ALatinaSurCoche::ALatinaSurCoche()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	Caja = CreateDefaultSubobject<UBoxComponent>(TEXT("Caja"));
	RootComponent = Caja;
	Caja->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);       // por defecto una caja solo responde a consultas, y entonces no tiene masa
	Caja->SetCollisionObjectType(ECC_Vehicle);
	Caja->SetCollisionResponseToAllChannels(ECR_Block);
	Caja->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
	Caja->SetCanEverAffectNavigation(false);
	Caja->CanCharacterStepUpOn = ECB_No;
	Carga = CreateDefaultSubobject<USceneComponent>(TEXT("Carga"));
	Carga->SetupAttachment(Caja);
	Cuerpo = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Cuerpo"));
	Cuerpo->SetupAttachment(Carga);
	Cuerpo->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Cuerpo->NumCustomDataFloats = 2;
	auto Pieza = [this](const TCHAR* Nombre, int32 k)
	{
		UStaticMeshComponent* P = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("%s%d"), Nombre, k));
		P->SetupAttachment(Carga);
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		return P;
	};
	for (int32 k = 0; k < 4; ++k)
	{
		Ruedas.Add(Pieza(TEXT("Rueda"), k));
	}
	for (int32 k = 0; k < 2; ++k)
	{
		for (TArray<TObjectPtr<UStaticMeshComponent>>* L : {&Frenos, &Faros, &Destellos})
		{
			UStaticMeshComponent* P = Pieza(L == &Frenos ? TEXT("Freno") : L == &Faros ? TEXT("Faro") : TEXT("Destello"), k);
			P->SetVisibility(false);
			P->SetCastShadow(false);
			L->Add(P);
		}
	}
	Foco = CreateDefaultSubobject<USpotLightComponent>(TEXT("Foco"));
	Foco->SetupAttachment(Carga);
	Foco->SetIntensityUnits(ELightUnits::Candelas);
	Foco->SetIntensity(9000);
	Foco->SetLightColor(FLinearColor(1, .95f, .86f));
	Foco->SetOuterConeAngle(34);
	Foco->SetInnerConeAngle(12);
	Foco->SetAttenuationRadius(5200);
	Foco->SetVisibility(false);

	Brazo = CreateDefaultSubobject<USpringArmComponent>(TEXT("Brazo"));
	Brazo->SetupAttachment(RootComponent);
	Brazo->bUsePawnControlRotation = true;
	Brazo->bInheritPitch = Brazo->bInheritRoll = Brazo->bInheritYaw = true;
	Brazo->bEnableCameraLag = true;
	Brazo->CameraLagSpeed = 12.f;
	Brazo->CameraLagMaxDistance = 120.f;
	Brazo->ProbeSize = 16.f;
	Camara = CreateDefaultSubobject<UCameraComponent>(TEXT("Camara"));
	Camara->SetupAttachment(Brazo, USpringArmComponent::SocketName);
	Camara->FieldOfView = 80.f;
	bUseControllerRotationYaw = false;
	AutoPossessAI = EAutoPossessAI::Disabled;
}

ALatinaSurCoche* ALatinaSurCoche::Crea(UWorld* Mundo, int32 Modelo, const FVector& Suelo, float Hacia, bool bSuelto, float Tono, float Color)
{
	if (!Mundo || !Fichas().IsValidIndex(Modelo))
	{
		return nullptr;
	}
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ALatinaSurCoche* C = Mundo->SpawnActor<ALatinaSurCoche>(Suelo + FVector(0, 0, 80), FRotator(0, Hacia, 0), P);
	if (C)
	{
		C->Modelo = Modelo;
		C->ColorTono = Tono;
		C->ColorCual = Color;
		C->Viste();
		C->SetActorLocation(Suelo + FVector(0, 0, C->Centro + (bSuelto ? 3 : 0)), false, nullptr, ETeleportType::TeleportPhysics);
		if (bSuelto)
		{
			C->Suelta();
		}
	}
	return C;
}

void ALatinaSurCoche::Viste()
{
	const FLatinaSurFicha& F = Ficha();
	const float Bajo = F.Rueda * .92f, Alto = F.Alto * (F.Alto > 250 ? .98f : .90f);
	Caja->SetBoxExtent(FVector(F.Largo / 2 - 12, F.Ancho / 2 - 3, (Alto - Bajo) / 2));
	Centro = (Alto + Bajo) / 2;
	Carga->SetRelativeLocation(FVector(0, 0, -Centro));
	Cuerpo->SetStaticMesh(Malla(TEXT("coche_") + F.Nombre + TEXT("_caja")));
	Cuerpo->ClearInstances();
	Cuerpo->AddInstance(FTransform::Identity);
	Cuerpo->SetCustomDataValue(0, 0, ColorTono, false);
	Cuerpo->SetCustomDataValue(0, 1, ColorCual, true);
	UStaticMesh* R = Malla(TEXT("coche_") + F.Nombre + TEXT("_rueda"));
	for (int32 k = 0; k < 4; ++k)
	{
		Ruedas[k]->SetStaticMesh(R);
		Ruedas[k]->SetRelativeLocation(FVector(k < 2 ? F.EjeDel : F.EjeTras, k % 2 ? F.Via : -F.Via, F.Rueda));
	}
	UStaticMesh* Rojo = Malla(TEXT("luz_freno"));
	UStaticMesh* Blanco = Malla(TEXT("luz_faro"));
	const bool bBus = F.Alto > 250;
	// Los turismos llevan una malla con la forma justa del cristal encendido; el autobús, dos luces sueltas
	UStaticMesh* Delante = bBus ? nullptr : Malla(TEXT("coche_") + F.Nombre + TEXT("_faros"));
	UStaticMesh* Detras = bBus ? nullptr : Malla(TEXT("coche_") + F.Nombre + TEXT("_pilotos"));
	for (int32 k = 0; k < 2; ++k)
	{
		const float S = k ? 1.f : -1.f;
		Frenos[k]->SetStaticMesh(Rojo);
		Frenos[k]->SetRelativeLocation(FVector(-F.Largo / 2 + (bBus ? -1.5f : 9), S * F.Ancho * (bBus ? .37f : .355f), F.Nombre == TEXT("todocamino") ? 93 : F.Nombre == TEXT("furgoneta") ? 102 : bBus ? 78 : 83));
		Frenos[k]->SetRelativeRotation(FRotator(0, 180 - S * (bBus ? 0 : 24), 0));
		Faros[k]->SetStaticMesh(Blanco);
		Faros[k]->SetRelativeLocation(FVector(F.Largo / 2 - (bBus ? -1.5f : 17), S * F.Ancho * (bBus ? .37f : .345f), F.Nombre == TEXT("todocamino") ? 80 : F.Nombre == TEXT("furgoneta") ? 83 : bBus ? 78 : 68));
		Faros[k]->SetRelativeRotation(FRotator(0, S * (bBus ? 0 : 32), 0));
		if (Delante && Detras)
		{
			Faros[k]->SetStaticMesh(k ? nullptr : Delante);
			Frenos[k]->SetStaticMesh(k ? nullptr : Detras);
			Faros[k]->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
			Frenos[k]->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		}
		if (F.Nombre == TEXT("patrulla"))
		{
			Destellos[k]->SetStaticMesh(Malla(TEXT("destello_azul")));
			Destellos[k]->SetRelativeLocation(FVector(F.Largo / 2 - 239, S * 36, 153));
			Destellos[k]->SetRelativeScale3D(FVector(1.12f, 1.02f, 1.12f));
		}
	}
	Foco->SetRelativeLocationAndRotation(FVector(F.Largo / 2 + 6, 0, 72), FRotator(-5, 0, 0));
	Brazo->SetRelativeLocation(FVector(0, 0, F.Alto - Centro + (bBus ? 40 : 12)));
	Brazo->TargetArmLength = F.Largo * (bBus ? 1.05f : 1.12f) + 130;
	Brazo->SocketOffset = FVector(0, 0, bBus ? 130 : 74);
	Cuerpo->SetCastShadow(true);
}

FVector ALatinaSurCoche::Suelo() const
{
	return Carga->GetComponentLocation();
}

void ALatinaSurCoche::Impulsa(const FVector& Velocidad)
{
	if (bSuelto)
	{
		Caja->SetPhysicsLinearVelocity(Velocidad);
		Caja->SetPhysicsAngularVelocityInDegrees(FVector::ZeroVector);
	}
}

float ALatinaSurCoche::Marcha() const
{
	return bSuelto ? float(FVector::DotProduct(Caja->GetPhysicsLinearVelocity(), GetActorForwardVector())) : float(Antes.X);
}

void ALatinaSurCoche::Lleva(const FVector& Donde, const FQuat& Giro, float Velocidad, float QueVolante, float Delta)
{
	Antes.X = Velocidad;
	SetActorLocationAndRotation(Donde + Giro.GetUpVector() * Centro, Giro);
	Gira = FMath::FInterpTo(Gira, QueVolante, Delta, 8.f);
	const FLatinaSurFicha& F = Ficha();
	for (int32 k = 0; k < 4; ++k)
	{
		Vueltas[k] = FMath::Fmod(Vueltas[k] + Velocidad / F.Rueda * Delta, UE_TWO_PI);
		const float S = k % 2 ? 1.f : -1.f;
		// La cara buena de la rueda mira hacia fuera: las de la derecha van giradas
		Ruedas[k]->SetRelativeRotation(FQuat(FVector::UpVector, FMath::DegreesToRadians((k < 2 ? Gira : 0) + (S > 0 ? 180 : 0))) * FQuat(FVector::RightVector, S > 0 ? -Vueltas[k] : Vueltas[k]));
	}
	Luces();
}

void ALatinaSurCoche::Suelta(const FVector& Velocidad)
{
	if (bSuelto)
	{
		return;
	}
	bSuelto = true;
	const FVector V = Velocidad.IsZero() ? GetActorForwardVector() * Antes.X : Velocidad;
	if (!Resbala)
	{
		Resbala = NewObject<UPhysicalMaterial>(this);
		Resbala->Friction = .22f;
		Resbala->Restitution = .12f;
		Resbala->FrictionCombineMode = EFrictionCombineMode::Min;
		Resbala->bOverrideFrictionCombineMode = true;
	}
	Caja->SetPhysMaterialOverride(Resbala);
	Caja->SetSimulatePhysics(true);
	Caja->SetMassOverrideInKg(NAME_None, Ficha().Masa, true);
	Caja->SetCenterOfMass(FVector(Ficha().Largo * .015f, 0, -Centro + Ficha().Rueda * (Ficha().Alto > 250 ? 1.9f : 1.45f)));
	Caja->SetAngularDamping(.35f);
	Caja->SetLinearDamping(.01f);
	Caja->SetNotifyRigidBodyCollision(true);
	Caja->OnComponentHit.AddUniqueDynamic(this, &ALatinaSurCoche::AlChocar);
	Caja->SetPhysicsLinearVelocity(V);
	Antes = V;
	Abandonado = GetWorld()->GetTimeSeconds();
	// Desde ahora se puede coger, y se recoge cuando queda lejos y nadie lo mira
	if (ALatinaSurTrafico* Trafico = ALatinaSurTrafico::Del(GetWorld()))
	{
		Trafico->Cuida(this);
	}
}

/** Una pasada de la física de las ruedas. Fuerzas en kg·cm/s². */
void ALatinaSurCoche::Rueda(float H)
{
	const FLatinaSurFicha& F = Ficha();
	const FTransform T = Caja->GetComponentTransform();
	const FVector Arriba = T.GetUnitAxis(EAxis::Z), Frente = T.GetUnitAxis(EAxis::X);
	const FVector V = Caja->GetPhysicsLinearVelocity();
	const float Va = float(FVector::DotProduct(V, Frente));
	// Volante: menos ángulo cuanto más deprisa
	const float Tope = FMath::GetMappedRangeValueClamped(FVector2f(0, 3600), FVector2f(F.Alto > 250 ? 42.f : 36.f, 7.f), FMath::Abs(Va));
	Gira = FMath::FInterpConstantTo(Gira, Volante * Tope, H, FMath::Abs(Volante) < .05f ? 130.f : 95.f);
	const float Cuarto = F.Masa / 4, Omega = UE_TWO_PI * F.Dureza;
	const float Muelle = Cuarto * Omega * Omega, Amortigua = 2 * .42f * Omega * Cuarto;
	const bool bMarchaAtras = Acelera < 0 && Va < 60;
	const float Pide = bRoto ? 0 : Acelera > 0 ? (Va > -100 ? Acelera : 0) : bMarchaAtras ? Acelera * .55f : 0;
	const float Pisa = (Acelera < 0 && !bMarchaAtras) || (Acelera > 0 && Va < -100) ? FMath::Abs(Acelera) : 0;
	bFrenando = Pisa > .05f || bFrenoMano;
	const float Vms = FMath::Abs(Va) / 100, Tp = bMarchaAtras ? 11.f : F.Tope / 3.6f;
	float Empuje = Pide * FMath::Min(F.Potencia * 1000 / FMath::Max(Vms, 5.f), F.Masa * 5.8f) * 100;
	Empuje *= FMath::Clamp((Tp - Vms) / (Tp * .12f), 0.f, 1.f);
	Motor = FMath::FInterpTo(Motor, FMath::Clamp(.12f + .5f * FMath::Abs(Pide) + .55f * FMath::Frac(FMath::Min(Vms / 11.f, 4.8f)) * FMath::Min(1.f, Vms / 4), 0.f, 1.f), H, 6.f);
	FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurRueda), false, this);
	float Resbalon = 0;
	int32 Tocan = 0;
	for (int32 k = 0; k < 4; ++k)
	{
		const bool bDel = k < 2;
		const FVector Buje(bDel ? F.EjeDel : F.EjeTras, k % 2 ? F.Via : -F.Via, F.Rueda - Centro);
		const FVector Eje = T.TransformPosition(Buje);
		FHitResult Toca;
		const FVector Desde = Eje + Arriba * 34, Hasta = Eje - Arriba * (F.Rueda - Bola + Estira);
		bApoya[k] = GetWorld()->SweepSingleByObjectType(Toca, Desde, Hasta, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeSphere(Bola), Fuera) && !Toca.bStartPenetrating && Toca.ImpactNormal.Z > .45;
		float Hunde = -Estira;
		if (bApoya[k])
		{
			Hunde = float(FVector::DotProduct(Toca.Location - Eje, Arriba)) + F.Rueda - Bola;
			// un bordillo no llega de golpe: la goma y el muelle lo reparten
			Hunde = FMath::Min(Hunde, Sube[k] + 420 * H);
		}
		Sube[k] = bApoya[k] ? FMath::Clamp(Hunde, -Estira, Encoge + 9) : FMath::FInterpTo(Sube[k], -Estira, H, 9.f);
		float Giro = Va / F.Rueda;
		if (bApoya[k])
		{
			++Tocan;
			const FVector N = (Toca.ImpactNormal + Arriba).GetSafeNormal();
			const FVector P = Toca.ImpactPoint;
			const FVector Vp = Caja->GetPhysicsLinearVelocityAtPoint(P);
			float Peso = Cuarto * G + Muelle * Sube[k] - Amortigua * float(FVector::DotProduct(Vp, N));
			Peso += Sube[k] > Encoge ? Muelle * 5 * (Sube[k] - Encoge) : 0;
			Peso = FMath::Clamp(Peso, 0.f, Cuarto * G * 6);
			const FVector Rumbo = FVector::VectorPlaneProject(FQuat(Arriba, FMath::DegreesToRadians(bDel ? Gira : 0)).RotateVector(Frente), N).GetSafeNormal();
			const FVector Lado = FVector::CrossProduct(N, Rumbo);
			const float Largo = float(FVector::DotProduct(Vp, Rumbo)), Ancho = float(FVector::DotProduct(Vp, Lado));
			const bool bManoAqui = bFrenoMano && !bDel;
			const float Agarra = F.Agarre * (bManoAqui ? .55f : 1.08f) * Peso;
			// De lado: lo justo para no irse, hasta donde da la goma
			const float Angulo = FMath::Atan2(FMath::Abs(Ancho), FMath::Abs(Largo) + 120);
			const float Curva = FMath::Sin(1.55f * FMath::Atan(9.f * Angulo));
			float Fy = -FMath::Sign(Ancho) * FMath::Min(Agarra * Curva, FMath::Abs(Ancho) * Cuarto / H * .62f);
			const bool bTira = F.Tira == 2 || (F.Tira == 0) == bDel;
			float Fx = bTira ? Empuje / (F.Tira == 2 ? 4 : 2) : 0;
			const float Freno = Pisa * Cuarto * G * (bDel ? 1.25f : .85f) + (bManoAqui ? Cuarto * G * .75f : 0) + (Pide == 0 && Pisa == 0 ? Cuarto * (Vms < 1.5f ? 160 : 45) : 0) + Cuarto * 12;
			Fx -= FMath::Sign(Largo) * FMath::Min(Freno, FMath::Abs(Largo) * Cuarto / H * .8f);
			const float Total = FMath::Sqrt(Fx * Fx + Fy * Fy);
			if (Total > Agarra && Total > 1)
			{
				Fx *= Agarra / Total;
				Fy *= Agarra / Total;
				Resbalon += FMath::Clamp((FMath::Abs(Ancho) - 180) / 500, 0.f, 1.f);
				Giro = bManoAqui ? 0 : bTira && Pide > .5f && Vms < 12 ? Giro + 22 * Pide : Giro;
			}
			// Las fuerzas de la goma se aplican algo más altas que el suelo: menos balanceo, y no vuelca en cada curva
			Caja->AddForceAtLocation(N * Peso, Eje);
			Caja->AddForceAtLocation(Rumbo * Fx + Lado * Fy, P + Arriba * (F.Alto > 250 ? 62 : 27));
		}
		Vueltas[k] = FMath::Fmod(Vueltas[k] + Giro * H, UE_TWO_PI);
	}
	Derrapa = FMath::FInterpTo(Derrapa, FMath::Min(1.f, Resbalon), H, 8.f);
	const float Vt = float(V.Size());
	Caja->AddForce(-V * (Vt * .0042f * (F.Ancho * F.Alto / 26000)));
	if (Tocan > 2)
	{
		Caja->AddForce(-Arriba * FMath::Min(Vms * Vms * 90, F.Masa * G * .25f));      // pegado al suelo a velocidad alta
	}
	else if (Tocan == 0)
	{
		// En el aire se endereza un poco
		const FVector Tuerce = FVector::CrossProduct(Arriba, FVector::UpVector) * 1.6f - Caja->GetPhysicsAngularVelocityInRadians() * .5f;
		Caja->AddTorqueInRadians(Tuerce, NAME_None, true);
	}
}

void ALatinaSurCoche::Tick(float Delta)
{
	Super::Tick(Delta);
	if (!bSuelto)
	{
		return;
	}
	const FVector Ahora = Caja->GetPhysicsLinearVelocity();
	const bool bDormido = !Dentro && Acelera == 0 && Ahora.SizeSquared() < 16 && Tick_Quieto(Ahora);
	if (!bDormido)
	{
		Caja->WakeAllRigidBodies();
		Rueda(FMath::Clamp(Delta, .004f, .034f));
	}
	Metros += Dentro ? Ahora.Size() * Delta / 100 : 0;
	Antes = Ahora;
	UltimoGolpe -= Delta;
	const FLatinaSurFicha& F = Ficha();
	for (int32 k = 0; k < 4; ++k)
	{
		const float S = k % 2 ? 1.f : -1.f;
		Ruedas[k]->SetRelativeLocation(FVector(k < 2 ? F.EjeDel : F.EjeTras, S * F.Via, F.Rueda + FMath::Clamp(Sube[k], -Estira, Encoge)));
		Ruedas[k]->SetRelativeRotation(FQuat(FVector::UpVector, FMath::DegreesToRadians((k < 2 ? Gira : 0) + (S > 0 ? 180 : 0))) * FQuat(FVector::RightVector, S > 0 ? -Vueltas[k] : Vueltas[k]));
	}
	// Volcado y parado un rato, se vuelve a poner derecho
	Volcado = GetActorUpVector().Z < .35 && Ahora.Size() < 120 ? Volcado + Delta : 0;
	if (Volcado > 2.2f)
	{
		Volcado = 0;
		SetActorLocationAndRotation(GetActorLocation() + FVector(0, 0, 90), FRotator(0, GetActorRotation().Yaw, 0), false, nullptr, ETeleportType::TeleportPhysics);
		Caja->SetPhysicsLinearVelocity(FVector::ZeroVector);
		Caja->SetPhysicsAngularVelocityInRadians(FVector::ZeroVector);
	}
	if (Vida < 420)
	{
		Bocanada -= Delta;
		if (ALatinaSurEfectos* E = Bocanada <= 0 ? ALatinaSurEfectos::Del(GetWorld()) : nullptr)
		{
			Bocanada = bRoto ? .09f : .16f;
			E->Humo(GetActorTransform().TransformPosition(FVector(F.Largo * .34f, FMath::FRandRange(-40.f, 40.f), 25)), bRoto ? 95 : 48, bRoto || Vida < 200 ? .92f : .35f);
		}
	}
	if (Dentro)
	{
		Abandonado = GetWorld()->GetTimeSeconds();
		if (AController* Mando = GetController())
		{
			SinMirar += Delta;
			const float Va = Marcha();
			if (SinMirar > .9f && (FMath::Abs(Va) > 250 || SinMirar < 11.5f && SinMirar > 9))      // en marcha, y al subirse: la cámara se pone detrás
			{
				const FRotator Detras(FMath::Clamp(float(GetActorRotation().Pitch) * .5f, -14.f, 12.f) - 9, GetActorRotation().Yaw + (Va < -250 ? 180 : 0), 0);
				Mando->SetControlRotation(FMath::RInterpTo(Mando->GetControlRotation(), Detras, Delta, 2.8f));
			}
			Camara->SetFieldOfView(FMath::FInterpTo(Camara->FieldOfView, 79 + FMath::Clamp(FMath::Abs(Va) / 160, 0.f, 20.f), Delta, 3.f));
		}
	}
	else if (!GetController() && !bSirena)
	{
		Acelera = 0;
		Volante = 0;
		bFrenoMano = true;
	}
	Luces();
	Ruido(Delta);
}

/** Motor, neumáticos y sirena. Solo suena lo que está cerca de alguien o lleva a alguien. */
void ALatinaSurCoche::Ruido(float Delta)
{
	EmisoraVista = FMath::Max(0.f, EmisoraVista - Delta);
	auto Pon = [this](TObjectPtr<UAudioComponent>& Cual, const TCHAR* Nombre, bool bSi, float Volumen, float Tono, float Alcance)
	{
		if (bSi && !Cual)
		{
			Cual = ULatinaSurSonido::Pega(Caja, Nombre, Volumen, Alcance);
		}
		if (Cual)
		{
			Cual->SetVolumeMultiplier(bSi ? FMath::Max(.001f, Volumen * ULatinaSurSonido::General) : .001f);
			Cual->SetPitchMultiplier(Tono);
		}
	};
	const float Va = FMath::Clamp(KmH() / Ficha().Tope, 0.f, 1.2f);
	// Las marchas: el tono sube y cae cinco veces hasta la punta
	const float Marchas = Va * 5, Resto = Marchas - FMath::FloorToFloat(Marchas);
	const float Giran = KmH() < 3 ? .12f + .5f * FMath::Abs(Acelera) : FMath::Clamp(.28f + .5f * Resto + .12f * FMath::Min(4.f, FMath::FloorToFloat(Marchas)) / 4, .12f, 1.f);
	Motor = FMath::FInterpTo(Motor, Giran, Delta, 7);
	Pon(SuenaMotor, TEXT("motor"), !bRoto && (Dentro || bSirena), .34f + .4f * Motor + .16f * FMath::Abs(Acelera), (Ficha().Masa > 5000 ? .5f : 1.f) * (.55f + 1.15f * Motor), 6000);
	Pon(SuenaRueda, TEXT("derrape"), Derrapa > .3f && KmH() > 14, FMath::Clamp(Derrapa * .55f, 0.f, .6f), .92f + .1f * Derrapa, 6000);
	Pon(SuenaSirena, TEXT("sirena"), bSirena && !bRoto, .7f, 1, 16000);
	if (SuenaRadio && !Dentro)
	{
		SuenaRadio->Stop();
		SuenaRadio = nullptr;
	}
}

void ALatinaSurCoche::Radio(int32 Cual)
{
	struct FEmisora { const TCHAR* Nombre; const TCHAR* Sonido; };
	static const FEmisora Todas[] = {{TEXT("Radio Toldo Verde   ·   rumba y sobremesa"), TEXT("radio_toldo")}, {TEXT("Suburbana 87,3   ·   electrónica de extrarradio"), TEXT("radio_suburbana")}, {TEXT("Onda Azotea   ·   noches lentas"), TEXT("radio_azotea")}};
	static int32 Puesta = -1;                                   // la misma en todos los coches
	Puesta = Cual >= -1 ? Cual : (Puesta + 2) % (UE_ARRAY_COUNT(Todas) + 1) - 1;
	if (SuenaRadio)
	{
		SuenaRadio->Stop();
		SuenaRadio = nullptr;
	}
	EmisoraVista = 4;
	EmisoraTexto = TEXT("Radio apagada");
	if (Puesta >= 0 && Puesta < int32(UE_ARRAY_COUNT(Todas)))
	{
		EmisoraTexto = Todas[Puesta].Nombre;
		if (USoundBase* S = ULatinaSurSonido::Dame(Todas[Puesta].Sonido))
		{
			SuenaRadio = UGameplayStatics::SpawnSound2D(this, S, ULatinaSurSonido::Musica * .75f, 1, FMath::Fmod(float(FPlatformTime::Seconds()), 60.f), nullptr, false, false);
		}
	}
}

bool ALatinaSurCoche::Tick_Quieto(const FVector& V) const
{
	return bApoya[0] && bApoya[1] && bApoya[2] && bApoya[3] && GetActorUpVector().Z > .97 && Caja->GetPhysicsAngularVelocityInRadians().SizeSquared() < .0004;
}

void ALatinaSurCoche::Luces()
{
	const bool bNoche = ALatinaSurCielo::EsDeNoche(GetWorld());
	const bool bVa = !bRoto && (Dentro || !bSuelto || bSirena || bLuces);
	for (int32 k = 0; k < 2; ++k)
	{
		const bool bDetras = bVa && (bFrenando || bNoche);
		if (Frenos[k]->IsVisible() != bDetras)
		{
			Frenos[k]->SetVisibility(bDetras);
		}
		if (Faros[k]->IsVisible() != (bVa && bNoche))
		{
			Faros[k]->SetVisibility(bVa && bNoche);
		}
		if (Destellos[k]->GetStaticMesh())
		{
			const bool bLuce = bSirena && FMath::Fmod(GetWorld()->GetTimeSeconds() * 3.4f + k * .5f, 1.f) < .5f;
			if (Destellos[k]->IsVisible() != bLuce)
			{
				Destellos[k]->SetVisibility(bLuce);
			}
		}
	}
	const bool bAlumbra = bNoche && (Dentro || bLuces) && !bRoto;
	if (Foco->IsVisible() != bAlumbra)
	{
		Foco->SetVisibility(bAlumbra);
	}
}

void ALatinaSurCoche::AlChocar(UPrimitiveComponent* Mio, AActor* Otro, UPrimitiveComponent* Suyo, FVector Impulso, const FHitResult& Toca)
{
	const float Golpe = float(Impulso.Size()) / Ficha().Masa;      // cambio de velocidad, cm/s
	if (Golpe < 90)
	{
		return;
	}
	ALatinaSurTrafico* Trafico = ALatinaSurTrafico::Del(GetWorld());
	if (ALatinaSurCoche* C = Cast<ALatinaSurCoche>(Otro))
	{
		if (!C->bSuelto)
		{
			C->bConDuenno = true;
			C->Suelta(C->GetActorForwardVector() * C->Antes.X * .6f + Antes * FMath::Min(1.f, Ficha().Masa / C->Ficha().Masa) * .45f);
			C->Dana(Golpe * .35f, this);
			if (Dentro)
			{
				ALatinaSurPolicia::Avisa(GetWorld(), ELatinaSurFalta::Choque, GetActorLocation());
			}
		}
	}
	else if (Trafico && Golpe > 160)
	{
		Trafico->Despierta(Cast<UInstancedStaticMeshComponent>(Suyo), Toca.Item, Antes * .4f);
	}
	if (UltimoGolpe <= 0 && Golpe > 220)
	{
		UltimoGolpe = .35f;
		++Golpes;
		Dana(FMath::Square(Golpe / 100) * (Dentro ? .95f : 1.7f), Otro);          // el que llevas aguanta más: hacen falta unos cuantos golpes de verdad
		ULatinaSurSonido::Suena(this, TEXT("choque"), Toca.ImpactPoint, FMath::Clamp(Golpe / 900, .25f, 1.f));
	}
}

float ALatinaSurCoche::TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con)
{
	Dana(Cuanto * 2.2f, Con);
	return Cuanto;
}

void ALatinaSurCoche::Dana(float Cuanto, AActor* DeQuien)
{
	Vida = FMath::Max(0.f, Vida - Cuanto);
	if (Vida <= 0 && !bRoto)
	{
		bRoto = true;
		bSirena = false;
		Acelera = 0;
		ACharacter* Quien = Dentro;
		const bool bFuera = Quien && Baja(true);
		if (ALatinaSurEfectos* E = ALatinaSurEfectos::Del(GetWorld()))
		{
			E->Revienta(GetActorLocation(), DeQuien ? DeQuien : this);
		}
		if (bFuera)
		{
			Quien->TakeDamage(55, FDamageEvent(), nullptr, this);
		}
	}
}

bool ALatinaSurCoche::Monta(ACharacter* Quien)
{
	AController* Mando = Quien ? Quien->GetController() : nullptr;
	if (!Mando || Dentro)
	{
		return false;
	}
	if (ALatinaSurTrafico* Trafico = ALatinaSurTrafico::Del(GetWorld()))
	{
		Trafico->Olvida(this);
	}
	if (!bSuelto || bConDuenno)
	{
		// Quien lo llevaba sale corriendo
		if (ALatinaSurGente* Gente = ALatinaSurGente::Del(GetWorld()))
		{
			Gente->Echa(Suelo() + GetActorRightVector() * -(Ficha().Ancho / 2 + 55), GetActorRotation().Yaw - 90);
		}
		ALatinaSurPolicia::Avisa(GetWorld(), ELatinaSurFalta::Robo, GetActorLocation());
	}
	Suelta();
	bConDuenno = bFrenoMano = false;
	Dentro = Quien;
	Metros = 0;
	Golpes = 0;
	SinMirar = 9;
	const FRotator Mirada = Mando->GetControlRotation();
	Quien->GetCharacterMovement()->StopMovementImmediately();
	Quien->GetCharacterMovement()->DisableMovement();
	Quien->SetActorEnableCollision(false);
	Quien->SetActorHiddenInGame(true);
	Quien->AttachToActor(this, FAttachmentTransformRules::SnapToTargetNotIncludingScale);
	Mando->Possess(this);
	Mando->SetControlRotation(FRotator(-10, Mirada.Yaw, 0));
	return true;
}

bool ALatinaSurCoche::Baja(bool bALaFuerza)
{
	ACharacter* Quien = Dentro;
	AController* Mando = GetController();
	if (!Quien || !Mando || (!bALaFuerza && FMath::Abs(Marcha()) > 700))
	{
		return false;
	}
	const float Alto = Quien->GetCapsuleComponent()->GetScaledCapsuleHalfHeight(), Ancho = Quien->GetCapsuleComponent()->GetScaledCapsuleRadius();
	const FRotator Hacia(0, GetActorRotation().Yaw, 0);
	const FVector Pie = Suelo();
	FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurBajaCoche), false, this);
	Fuera.AddIgnoredActor(Quien);
	const float Lado = Ficha().Ancho / 2 + 52, Punta = Ficha().Largo / 2 + 60;
	FVector Donde = Pie + FVector(0, 0, Ficha().Alto + Alto + 30);
	for (const FVector& D : {FVector(15, -Lado, 0), FVector(15, Lado, 0), FVector(-90, -Lado, 0), FVector(-90, Lado, 0), FVector(-Punta, 0, 0), FVector(Punta, 0, 0)})
	{
		const FVector Prueba = Pie + Hacia.RotateVector(D);
		FHitResult Toca;
		if (GetWorld()->SweepSingleByChannel(Toca, Prueba + FVector(0, 0, Alto + 90), Prueba + FVector(0, 0, Alto - 130), FQuat::Identity, ECC_Pawn, FCollisionShape::MakeCapsule(Ancho, Alto), Fuera) && !Toca.bStartPenetrating && Toca.ImpactNormal.Z > .6f)
		{
			Donde = Toca.Location + FVector(0, 0, 2);
			break;
		}
	}
	Dentro = nullptr;
	Acelera = Volante = 0;
	bFrenoMano = true;
	const FRotator Mirada = Mando->GetControlRotation();
	Quien->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	Quien->SetActorLocationAndRotation(Donde, Hacia, false, nullptr, ETeleportType::TeleportPhysics);
	Quien->SetActorHiddenInGame(false);
	Quien->SetActorEnableCollision(true);
	Quien->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	Mando->Possess(Quien);
	Mando->SetControlRotation(FRotator(-6, Mirada.Yaw, 0));
	return true;
}

void ALatinaSurCoche::SetupPlayerInputComponent(UInputComponent* Entrada)
{
	Super::SetupPlayerInputComponent(Entrada);
	const ULatinaSurControles* C = ULatinaSurControles::Dame();
	UEnhancedInputComponent* E = CastChecked<UEnhancedInputComponent>(Entrada);
	auto Lleva2 = [this](const FInputActionValue& V)
	{
		const FVector2D Eje = V.Get<FVector2D>();
		Volante = float(Eje.X);
		Acelera = float(Eje.Y);
	};
	E->BindActionValueLambda(C->Mover, ETriggerEvent::Triggered, Lleva2);
	E->BindActionValueLambda(C->Mover, ETriggerEvent::Completed, [this](const FInputActionValue&) { Volante = Acelera = 0; });
	E->BindActionValueLambda(C->Gas, ETriggerEvent::Triggered, [this](const FInputActionValue& V) { Acelera = V.Get<float>(); });
	E->BindActionValueLambda(C->Gas, ETriggerEvent::Completed, [this](const FInputActionValue&) { Acelera = 0; });
	E->BindActionValueLambda(C->Mirar, ETriggerEvent::Triggered, [this](const FInputActionValue& V)
	{
		const FVector2D Eje = V.Get<FVector2D>();
		AddControllerYawInput(Eje.X);
		AddControllerPitchInput(Eje.Y);
		SinMirar = 0;
	});
	E->BindActionValueLambda(C->Saltar, ETriggerEvent::Started, [this](const FInputActionValue&) { bFrenoMano = true; });
	E->BindActionValueLambda(C->Saltar, ETriggerEvent::Completed, [this](const FInputActionValue&) { bFrenoMano = false; });
	E->BindActionValueLambda(C->Usar, ETriggerEvent::Started, [this](const FInputActionValue&) { Baja(); });
	E->BindActionValueLambda(C->Recargar, ETriggerEvent::Started, [this](const FInputActionValue&) { Radio(); });
	E->BindActionValueLambda(C->Claxon, ETriggerEvent::Started, [this](const FInputActionValue&)
	{
		ULatinaSurSonido::Suena(this, TEXT("claxon"), GetActorLocation(), .8f, Ficha().Masa > 5000 ? .7f : 1.f);
		if (ALatinaSurGente* Gente = ALatinaSurGente::Del(GetWorld()))
		{
			Gente->Asusta(GetActorLocation() + GetActorForwardVector() * 500, 450);
		}
	});
	C->Comunes(E, this);
}

void ALatinaSurCoche::PawnClientRestart()
{
	Super::PawnClientRestart();
	ULatinaSurControles::Dame()->Activa(GetController());
}
