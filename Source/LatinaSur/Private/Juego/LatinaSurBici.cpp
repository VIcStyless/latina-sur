#include "Juego/LatinaSurBici.h"

#include "Camera/CameraComponent.h"
#include "CollisionQueryParams.h"
#include "Components/AudioComponent.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/DamageEvents.h"
#include "Engine/World.h"
#include "EnhancedInputComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputActionValue.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurControles.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurSonido.h"

namespace
{
	constexpr float G = 980.f;
	constexpr float Paso = 1.f / 120.f;
	constexpr float LargoBiela = 17.f;
}

ALatinaSurBici::ALatinaSurBici()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
	Bulto = CreateDefaultSubobject<UBoxComponent>(TEXT("Bulto"));
	Bulto->SetupAttachment(RootComponent);
	Bulto->SetRelativeLocation(FVector(0, 0, 52));
	Bulto->SetBoxExtent(FVector(80, 12, 46));
	Bulto->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	Bulto->SetCollisionObjectType(ECC_Pawn);
	Bulto->SetCollisionResponseToAllChannels(ECR_Ignore);
	Bulto->SetCollisionResponseToChannel(ECC_Pawn, ECR_Block);
	Bulto->SetCanEverAffectNavigation(false);
	Balanceo = CreateDefaultSubobject<USceneComponent>(TEXT("Balanceo"));
	Balanceo->SetupAttachment(RootComponent);

	auto Pieza = [this](const TCHAR* Nombre, USceneComponent* De)
	{
		UStaticMeshComponent* P = CreateDefaultSubobject<UStaticMeshComponent>(Nombre);
		P->SetupAttachment(De);
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		P->SetMobility(EComponentMobility::Movable);
		return P;
	};
	Cuadro = Pieza(TEXT("Cuadro"), Balanceo);
	Manillar = Pieza(TEXT("Manillar"), Cuadro);
	RuedaDel = Pieza(TEXT("RuedaDel"), Manillar);
	RuedaTras = Pieza(TEXT("RuedaTras"), Cuadro);
	Biela = Pieza(TEXT("Biela"), Cuadro);
	Pedales = {Pieza(TEXT("PedalI"), Cuadro), Pieza(TEXT("PedalD"), Cuadro)};

	Ciclista = CreateDefaultSubobject<UPoseableMeshComponent>(TEXT("Ciclista"));
	Ciclista->SetupAttachment(Balanceo);
	Ciclista->SetRelativeRotation(FRotator(0, -90, 0));
	Ciclista->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Ciclista->SetVisibility(false);

	Foco = CreateDefaultSubobject<USpotLightComponent>(TEXT("Foco"));
	Foco->SetupAttachment(Manillar);
	Foco->SetIntensityUnits(ELightUnits::Candelas);
	Foco->SetIntensity(24000);
	Foco->SetLightColor(FLinearColor(1, .95f, .86f));
	Foco->SetOuterConeAngle(32);
	Foco->SetInnerConeAngle(11);
	Foco->SetAttenuationRadius(5200);
	Foco->SetVisibility(false);
	Piloto = Pieza(TEXT("Piloto"), Cuadro);
	Piloto->SetVisibility(false);
	Piloto->SetCastShadow(false);
	Casco = Pieza(TEXT("Casco"), Ciclista);
	Casco->SetVisibility(false);

	Brazo = CreateDefaultSubobject<USpringArmComponent>(TEXT("Brazo"));
	Brazo->SetupAttachment(RootComponent);
	Brazo->SetRelativeLocation(FVector(0, 0, 125));
	Brazo->TargetArmLength = 360.f;
	Brazo->SocketOffset = FVector(0, 0, 45);
	Brazo->bUsePawnControlRotation = true;
	Brazo->bEnableCameraLag = true;
	Brazo->CameraLagSpeed = 11.f;
	Brazo->CameraLagMaxDistance = 90.f;
	Brazo->ProbeSize = 14.f;
	Camara = CreateDefaultSubobject<UCameraComponent>(TEXT("Camara"));
	Camara->SetupAttachment(Brazo, USpringArmComponent::SocketName);
	Camara->FieldOfView = 80.f;
	bUseControllerRotationYaw = false;
}

const FLatinaSurDosRuedas& ALatinaSurBici::Ficha() const
{
	static const FLatinaSurDosRuedas Suya;
	return Suya;
}

const FLatinaSurDosRuedas& ALatinaSurMoto::Ficha() const
{
	static const FLatinaSurDosRuedas Suya = []
	{
		FLatinaSurDosRuedas F;
		F.bMotor = true;
		F.Rotulo = TEXT("Montar en la moto");
		F.Radio = 31;
		F.Base = 138;
		F.Aguanta = 15;
		F.Tope = 3700;
		F.Fuerza = 1.1e6f;
		F.FuerzaMas = 1.6e6f;
		F.Tiron = 470;
		F.TironMas = 640;
		F.Frena = 860;
		F.Lanza = 25;
		F.Pedalier = FVector(-16, 0, 33);
		F.Sillin = FVector(-29, 0, 80);
		F.Direccion = FVector(40, 0, 84);
		F.Puno = FVector(-7.4f, 33, 22.2f);
		F.AnchoPedal = 18.5f;
		return F;
	}();
	return Suya;
}

void ALatinaSurBici::Malla(UStaticMeshComponent* Pieza, const TCHAR* Nombre) const
{
	Pieza->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Modelos/SM_%s"), Nombre)));
}

void ALatinaSurBici::BeginPlay()
{
	Super::BeginPlay();
	const FLatinaSurDosRuedas& F = Ficha();
	Manillar->SetRelativeLocation(F.Direccion);
	RuedaDel->SetRelativeLocation(FVector(F.Base / 2, 0, F.Radio) - F.Direccion);
	RuedaTras->SetRelativeLocation(FVector(-F.Base / 2, 0, F.Radio));
	Biela->SetRelativeLocation(F.Pedalier);
	Viste();
	Planta(GetActorLocation(), GetActorRotation().Yaw);
}

void ALatinaSurBici::Viste()
{
	// Tres colores de cuadro, según dónde esté
	static const TCHAR* Cuadros[] = {TEXT("bici_cuadro"), TEXT("bici_cuadro_b"), TEXT("bici_cuadro_c")};
	Malla(Cuadro, Cuadros[FMath::Abs(FMath::RoundToInt32(GetActorLocation().X / 90)) % 3]);
	Malla(Manillar, TEXT("bici_manillar"));
	Malla(RuedaDel, TEXT("bici_rueda"));
	Malla(RuedaTras, TEXT("bici_rueda"));
	Malla(Biela, TEXT("bici_biela"));
	Malla(Pedales[0], TEXT("bici_pedal"));
	Malla(Pedales[1], TEXT("bici_pedal"));
}

void ALatinaSurMoto::Viste()
{
	static const TCHAR* Colores[] = {TEXT(""), TEXT("_b"), TEXT("_c")};
	const FString Color = Colores[FMath::Abs(FMath::RoundToInt32(GetActorLocation().X / 90)) % 3];
	Malla(Cuadro, *(TEXT("moto_cuadro") + Color));
	Malla(Manillar, *(TEXT("moto_manillar") + Color));
	Malla(RuedaDel, TEXT("moto_rueda"));
	Malla(RuedaTras, TEXT("moto_rueda"));
	Malla(Casco, TEXT("moto_casco"));
	Malla(Piloto, TEXT("luz_freno"));
	Piloto->SetRelativeLocationAndRotation(FVector(-80.4f, 0, 79.4f), FRotator(0, 180, 0));
	Piloto->SetRelativeScale3D(FVector(1, .55f, .35f));
	Foco->SetRelativeLocationAndRotation(FVector(21, 0, -2), FRotator(-3, 0, 0));
	Bulto->SetRelativeLocation(FVector(0, 0, 56));
	Bulto->SetBoxExtent(FVector(98, 22, 50));
	Brazo->TargetArmLength = 400;
}

void ALatinaSurBici::Planta(const FVector& Donde, float Hacia)
{
	Sitio = Donde;
	Rumbo = Hacia;
	Velocidad = Giro = Cabeceo = SubeCuerpo = SubeSuelo = EnVuelo = Resto = 0;
	bAire = false;
	float Del = 0, Tras = 0;
	const FVector Frente = FRotator(0, Rumbo, 0).Vector() * Ficha().Base / 2;
	if (AlturaRueda(Sitio + Frente, Del) && AlturaRueda(Sitio - Frente, Tras))
	{
		Sitio.Z = (Del + Tras) / 2;
		Cabeceo = FMath::Atan2(Del - Tras, Ficha().Base);
	}
	Cuerpo = Sitio.Z;
	Inclina = Dentro || !Ruta.IsEmpty() ? 0 : -9;
	Coloca(0);
}

/** Altura del suelo bajo una rueda: la rueda baja como una bola hasta que toca, así no se mete en los huecos ni tropieza con las grietas. */
bool ALatinaSurBici::AlturaRueda(const FVector& Donde, float& Z) const
{
	const float Radio = Ficha().Radio;
	FHitResult Toca;
	FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurBici), false, this);
	const FVector Arriba(Donde.X, Donde.Y, Sitio.Z + Radio + 62), Abajo(Donde.X, Donde.Y, Sitio.Z - 260);
	const FCollisionObjectQueryParams Suelo(ECC_WorldStatic);
	if (GetWorld()->SweepSingleByObjectType(Toca, Arriba, Abajo, FQuat::Identity, Suelo, FCollisionShape::MakeSphere(Radio), Fuera) && !Toca.bStartPenetrating)
	{
		Z = Toca.Location.Z - Radio;
		return true;
	}
	if (GetWorld()->LineTraceSingleByObjectType(Toca, Arriba, Abajo, Suelo, Fuera))
	{
		Z = Toca.ImpactPoint.Z;
		return true;
	}
	return false;
}

void ALatinaSurBici::Avanza(float H)
{
	const FLatinaSurDosRuedas& F = Ficha();
	const float Base = F.Base, Radio = F.Radio, Aguanta = F.Aguanta;
	const float V = Velocidad;
	const float Tope = FMath::Min(36.f, FMath::RadiansToDegrees(FMath::Atan(Base * 680.f / FMath::Max(V * V, 1.f))));
	Giro = FMath::FInterpTo(Giro, float(Quiere.X) * Tope, H, bAire ? 3.f : 8.f);
	const float GiraRueda = FMath::Tan(FMath::DegreesToRadians(Giro));
	const float Vira = bAire ? float(Quiere.X) * .9f : V / Base * GiraRueda;       // rad/s
	Rumbo = FRotator::NormalizeAxis(Rumbo + FMath::RadiansToDegrees(Vira) * H);
	Inclina = FMath::FInterpTo(Inclina, FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan(V * (bAire ? 0 : Vira) / G)), -42.f, 42.f), H, 7.f);
	const FVector Frente = FRotator(0, Rumbo, 0).Vector();
	const float Coseno = FMath::Cos(Cabeceo), Seno = FMath::Sin(Cabeceo);

	if (!bAire)
	{
		float A = -G * Seno - 3.5e-5f * V * FMath::Abs(V);
		const float Pide = float(Quiere.Y);
		if (Pide > .05f)
		{
			// La potencia de unas piernas, con el tirón limitado al arrancar; en las bajadas, además, empuja con el cuerpo
			A += Pide * FMath::Min((bEsprinta ? F.FuerzaMas : F.Fuerza) / FMath::Max(V, 60.f), bEsprinta ? F.TironMas : F.Tiron);
			A += !F.bMotor && V > 200 ? .22f * G * FMath::Max(0.f, -Seno) : 0;
		}
		else if (Pide < -.05f)
		{
			A += V > 15 ? Pide * F.Frena : (V > -120 ? Pide * 90.f - V * .5f : 0);
		}
		const float Roza = (!Dentro && Ruta.IsEmpty() ? 900.f : 16.f) * H;
		Velocidad += A * H;
		Velocidad = FMath::Abs(Velocidad) <= Roza && Pide <= .05f ? 0 : Velocidad - FMath::Sign(Velocidad) * Roza;
		Velocidad = FMath::Clamp(Velocidad, -140.f, F.Tope);
	}

	// Por delante, a media altura: bordillos y badenes pasan por debajo; muros, coches y gente, no
	FVector Va = Frente * (Velocidad * Coseno * H);
	if (!Va.IsNearlyZero(1e-4))
	{
		FHitResult Choca;
		FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurBiciChoca), false, this);
		Fuera.AddIgnoredActor(Dentro.Get());
		FCollisionObjectQueryParams Que(ECC_WorldStatic);
		Que.AddObjectTypesToQuery(ECC_Pawn);
		const FVector Alto(0, 0, 102), Morro = Frente * (Velocidad > 0 ? 42 : -42);
		if (GetWorld()->SweepSingleByObjectType(Choca, Sitio + Alto + Morro - Va, Sitio + Alto + Morro + Va, FQuat::Identity, Que, FCollisionShape::MakeCapsule(24, 48), Fuera))
		{
			FVector N = Choca.ImpactNormal;
			N.Z = 0;
			N = N.IsNearlyZero(.05) ? -Frente * FMath::Sign(Velocidad) : N.GetSafeNormal();
			const float DeFrente = -FVector::DotProduct(Frente * FMath::Sign(Velocidad), N);
			if (DeFrente > 0)
			{
				const float Golpe = DeFrente * FMath::Abs(Velocidad);
				if (Golpe > 150)
				{
					++Golpes;
				}
				if (F.bMotor && Dentro && Golpe > 420)
				{
					Sale(Choca.ImpactPoint, Golpe);
					ALatinaSurGente* Gente = Golpe > 560 ? ALatinaSurGente::Del(GetWorld()) : nullptr;
					if (Gente && Gente->Hiere(Choca.GetComponent(), Golpe * .09f, Frente * Golpe * .8f))
					{
						ALatinaSurPolicia::Avisa(GetWorld(), ELatinaSurFalta::Atropello, Sitio);
					}
				}
				if (DeFrente > .55f)
				{
					Velocidad *= -.18f;
					Va = N * 1.5f;
				}
				else
				{
					// De refilón: resbala y endereza
					const FVector Largo = FVector::VectorPlaneProject(Frente, N).GetSafeNormal();
					Velocidad *= 1 - DeFrente * .8f;
					Rumbo += FMath::Clamp(FMath::FindDeltaAngleDegrees(Rumbo, float(Largo.Rotation().Yaw)), -260 * H, 260 * H);
					Va = Largo * (FMath::Abs(Velocidad) * H) + N * .6f;
				}
			}
		}
	}
	Sitio += Va;
	Metros += Va.Size() / 100;

	float Del = 0, Tras = 0;
	const bool bHay = AlturaRueda(Sitio + Frente * (Base / 2 * Coseno), Del) && AlturaRueda(Sitio - Frente * (Base / 2 * Coseno), Tras);
	const float Suelo = bHay ? (Del + Tras) / 2 : Sitio.Z - 100;
	if (bHay && !bAire)
	{
		UltimoBueno = Sitio;
	}
	else if (EnVuelo > 4)
	{
		Planta(UltimoBueno + FVector(0, 0, 30), Rumbo);      // se ha salido del mapa
		return;
	}
	if (!bAire)
	{
		const float Sube = FMath::Clamp((Suelo - float(Sitio.Z)) / H, -900.f, 900.f);
		SubeSuelo = FMath::Lerp(SubeSuelo, Sube, .35f);
		// Piernas y brazos: un muelle que empuja pero no tira
		const float Estira = Cuerpo - Suelo;
		SubeCuerpo += (FMath::Clamp(G - 120.f * Estira - 14.f * (SubeCuerpo - SubeSuelo), 0.f, 5 * G) - G) * H;
		Cuerpo += SubeCuerpo * H;
		if (Cuerpo - Suelo < -Aguanta)
		{
			Cuerpo = Suelo - Aguanta;
			SubeCuerpo = FMath::Max(SubeCuerpo, SubeSuelo);
		}
		if ((Cuerpo - Suelo > Aguanta && Velocidad > 260) || Sitio.Z - Suelo > 45)
		{
			bAire = true;
			EnVuelo = 0;
			Velocidad *= Coseno;
		}
		else
		{
			Sitio.Z = Suelo;
			Cabeceo = FMath::FInterpTo(Cabeceo, FMath::Atan2(Del - Tras, Base), H, 40.f);
		}
	}
	if (bAire)
	{
		EnVuelo += H;
		SubeCuerpo -= G * H;
		Sitio.Z += SubeCuerpo * H;
		Cuerpo = Sitio.Z + FMath::FInterpTo(Cuerpo - float(Sitio.Z), 0.f, H, 5.f);
		const float Hacia = FMath::Atan2(SubeCuerpo, FMath::Max(FMath::Abs(Velocidad), 200.f)) * .7f + float(Quiere.Y) * -.12f;
		Cabeceo = FMath::FInterpTo(Cabeceo, FMath::Clamp(Hacia, -.7f, .7f), H, 3.f);
		if (bHay && Sitio.Z <= Suelo)
		{
			const float Cuesta = FMath::Atan2(Del - Tras, Base);
			const float Golpe = FMath::Max(0.f, Velocidad * FMath::Tan(Cuesta) - SubeCuerpo);
			Velocidad = Velocidad * FMath::Cos(Cuesta) + SubeCuerpo * FMath::Sin(Cuesta);
			Velocidad *= Golpe > 800 ? .6f : 1.f;
			SubeSuelo = Velocidad * FMath::Sin(Cuesta);
			SubeCuerpo = FMath::Max(SubeCuerpo, SubeSuelo - 420);
			Sitio.Z = Cuerpo = Suelo;
			Vuelos += EnVuelo > .15f;
			bAire = false;
		}
	}
	RuedaGiro = FMath::Fmod(RuedaGiro + Velocidad / Radio * H, UE_TWO_PI);
	if (!bAire && Quiere.Y > .05f && Velocidad > 5)
	{
		BielaGiro = FMath::Fmod(BielaGiro + FMath::Clamp(Velocidad / (Radio * 2.3f), 2.5f, bEsprinta ? 12.5f : 9.5f) * H, UE_TWO_PI);
	}
	else if (Velocidad > 60)
	{
		// Sin pedalear, los pedales a la misma altura
		const float Llano = FMath::RoundToFloat(BielaGiro / UE_PI) * UE_PI;
		BielaGiro = FMath::FInterpTo(BielaGiro, Llano, H, 6.f);
	}
}

void ALatinaSurBici::Salta()
{
	if (!Ficha().bMotor && !bAire && FMath::Abs(Velocidad) > 80)
	{
		SubeCuerpo = FMath::Max(SubeSuelo, 0.f) * .8f + 330.f;
		bAire = true;
		EnVuelo = 0;
		Velocidad *= FMath::Cos(Cabeceo);
		Sitio.Z += 2;
	}
}

/** Un golpe fuerte en moto: desde unos 40 km/h, el motorista sale por encima del manillar. */
void ALatinaSurBici::Sale(const FVector& Contra, float Golpe)
{
	ULatinaSurSonido::Suena(this, TEXT("choque"), Contra, FMath::Clamp(Golpe / 1400, .2f, 1.f));
	if (Golpe > 1100 && SaleGolpe <= 0)
	{
		SaleGolpe = Golpe;
		SaleHacia = FRotator(0, Rumbo, 0).Vector() * FMath::Min(520.f, Golpe * .32f) + FVector(0, 0, 330);
	}
}

/** Lo que solo tiene la moto: el motor que se oye, las luces y el casco. */
void ALatinaSurBici::Motor(float Delta)
{
	const FLatinaSurDosRuedas& F = Ficha();
	const bool bNoche = ALatinaSurCielo::EsDeNoche(GetWorld()), bVa = Dentro || !Ruta.IsEmpty();
	Foco->SetVisibility(bVa && bNoche);
	Piloto->SetVisibility(bVa && (bNoche || (Quiere.Y < -.05f && Velocidad > 15)));
	// Seis marchas: el tono sube con las vueltas y cae al cambiar
	const float Va = FMath::Abs(Velocidad) / F.Tope * 6, Marcha = FMath::FloorToFloat(FMath::Min(Va, 5.f)), Gas = FMath::Max(0.f, float(Quiere.Y));
	const float Quiero = FMath::Abs(Velocidad) < 60 ? .16f + .3f * Gas : FMath::Clamp(.34f + .42f * (Va - Marcha) + .05f * Marcha + .12f * Gas, .16f, 1.f);
	Vueltas = FMath::FInterpTo(Vueltas, Quiero, Delta, 8);
	if (bVa && !Suena)
	{
		Suena = ULatinaSurSonido::Pega(Cuadro, TEXT("motor_moto"), .5f, 7000);
	}
	if (Suena)
	{
		Suena->SetVolumeMultiplier(bVa ? (.30f + .38f * Vueltas + .22f * Gas) * ULatinaSurSonido::General : .001f);
		Suena->SetPitchMultiplier(.52f + 1.35f * Vueltas);
	}
}

void ALatinaSurBici::SigueRuta()
{
	const float Base = Ficha().Base;
	const int32 N = Ruta.Num();
	const float Mira = 170 + FMath::Abs(Velocidad) * .32f;
	for (int32 k = 0; k < 40 && FVector::Dist2D(Ruta[Tramo], Sitio) < Mira && !(bSoloIda && Tramo == N - 1); ++k)
	{
		Tramo = (Tramo + 1) % N;
	}
	float Deja = Crucero;                    // lo que dejan correr las curvas que vienen, frenando antes de llegar
	if (bSoloIda)
	{
		double Lejos = FVector::Dist2D(Ruta[Tramo], Sitio);
		for (int32 k = Tramo; k + 2 < N && Lejos < 6000; ++k)
		{
			const FVector2D U(Ruta[k + 1] - Ruta[k]), V(Ruta[k + 2] - Ruta[k + 1]);
			const double Largo = (U.Size() + V.Size()) / 2;
			const float Tuerce = Largo > 1 ? FMath::Abs(FMath::FindDeltaAngleDegrees(float(FMath::RadiansToDegrees(FMath::Atan2(U.Y, U.X))), float(FMath::RadiansToDegrees(FMath::Atan2(V.Y, V.X))))) : 0;
			const double Cabe = FMath::Square(260.0) + 430 * Largo / FMath::Max(.01, FMath::DegreesToRadians(double(Tuerce)));
			Deja = FMath::Min(Deja, float(FMath::Sqrt(Cabe + 2 * 420 * Lejos)));
			Lejos += U.Size();
		}
		if (Tramo == N - 1)
		{
			const double Falta = FVector::Dist2D(Ruta[Tramo], Sitio);
			Deja = FMath::Min(Deja, float(FMath::Sqrt(2 * 420 * FMath::Max(0.0, Falta - 200))));
			if (Falta < 260 || (Velocidad < 60 && Falta < 600))
			{
				Ruta.Reset();
				Quiere = FVector2D(0, Velocidad > 60 ? -1 : 0);
				return;
			}
		}
	}
	const float Desvio = FMath::FindDeltaAngleDegrees(Rumbo, float((Ruta[Tramo] - Sitio).Rotation().Yaw));
	const float Gira = FMath::RadiansToDegrees(FMath::Atan(2 * Base * FMath::Sin(FMath::DegreesToRadians(Desvio)) / Mira));
	const float Tope = FMath::Min(36.f, FMath::RadiansToDegrees(FMath::Atan(Base * 680.f / FMath::Max(Velocidad * Velocidad, 1.f))));
	Quiere.X = FMath::Clamp(Gira / Tope, -1.f, 1.f);
	const float Quiero = FMath::Min(Deja, Crucero * (1 - .45f * FMath::Min(1.f, FMath::Abs(Desvio) / 60))) * (bSoloIda ? FMath::Clamp(1.25f - FMath::Abs(Desvio) / 75, .16f, 1.f) : 1.f);
	Quiere.Y = FMath::Clamp((Quiero - Velocidad) / 60, bSoloIda ? -1.f : -.6f, 1.f);
	Atascada = FMath::Abs(Velocidad) < 40 ? Atascada + GetWorld()->GetDeltaSeconds() : 0;
	if (Atascada > 4)
	{
		// Se ha trabado con algo: sigue desde el punto de la línea al que iba
		Atascada = 0;
		const FVector Sigue = Ruta[(Tramo + 1) % N];
		Planta(FVector(Ruta[Tramo].X, Ruta[Tramo].Y, (bSoloIda ? Sitio.Z : Ruta[Tramo].Z) + 60), (Sigue - Ruta[Tramo]).Rotation().Yaw);
	}
}

void ALatinaSurBici::Tick(float Delta)
{
	Super::Tick(Delta);
	if (EstaLibre() && !bAire && Velocidad == 0 && bPosada)
	{
		return;
	}
	if (!Ruta.IsEmpty())
	{
		SigueRuta();
	}
	else if (!Dentro)
	{
		Quiere = FVector2D::ZeroVector;
	}
	Resto = FMath::Min(Resto + Delta, .1f);
	while (Resto >= Paso)
	{
		Avanza(Paso);
		Resto -= Paso;
	}
	Coloca(Delta);
	bPosada = true;
	if (Ficha().bMotor)
	{
		Motor(Delta);
	}
	if (SaleGolpe > 0)
	{
		const float Golpe = SaleGolpe;
		SaleGolpe = 0;
		if (ACharacter* Quien = Dentro)
		{
			Baja(true);
			Quien->LaunchCharacter(SaleHacia, true, true);
			Quien->TakeDamage((Golpe - 900) * .045f, FDamageEvent(), nullptr, Quien);
		}
	}

	if (AController* Mando = Dentro ? GetController() : nullptr)
	{
		// La cámara vuelve detrás de la bici si el jugador no la toca
		SinMirar += Delta;
		if (SinMirar > 1.1f && Velocidad > 120)
		{
			const FRotator Ahora = Mando->GetControlRotation();
			const FRotator Detras(-9 + FMath::RadiansToDegrees(Cabeceo) * .35f, Rumbo, 0);
			Mando->SetControlRotation(FMath::RInterpTo(Ahora, Detras, Delta, 2.6f));
		}
		Camara->SetFieldOfView(FMath::FInterpTo(Camara->FieldOfView, 78 + FMath::Clamp(Velocidad / 100, 0.f, Ficha().bMotor ? 22.f : 14.f), Delta, 3.f));
	}
}

void ALatinaSurBici::Coloca(float Delta)
{
	SetActorLocationAndRotation(Sitio, FRotator(0, Rumbo, 0));
	const bool bLleva = Dentro || !Ruta.IsEmpty();
	Quieto = bLleva && FMath::Abs(Velocidad) < 45 && !bAire ? FMath::Min(Quieto + Delta * 4, 1.f) : FMath::Max(Quieto - Delta * 4, 0.f);
	const float Lado = bLleva ? Inclina - 7 * Quieto : Inclina;
	Balanceo->SetRelativeRotation(FQuat(FVector::ForwardVector, FMath::DegreesToRadians(-Lado)) * FQuat(FVector::RightVector, -Cabeceo));
	const FLatinaSurDosRuedas& F = Ficha();
	const float Lanza = FMath::DegreesToRadians(F.Lanza);
	Manillar->SetRelativeRotation(FQuat(FVector(-FMath::Sin(Lanza), 0, FMath::Cos(Lanza)), FMath::DegreesToRadians(Giro)));
	RuedaDel->SetRelativeRotation(FQuat(FVector::RightVector, RuedaGiro));
	RuedaTras->SetRelativeRotation(FQuat(FVector::RightVector, RuedaGiro));
	Biela->SetRelativeRotation(FQuat(FVector::RightVector, BielaGiro));
	for (int32 k = 0; k < 2; ++k)
	{
		const float S = k ? 1.f : -1.f;
		const float L = F.bMotor ? 0 : LargoBiela;                 // la moto lleva estribos, quietos
		Pedales[k]->SetRelativeLocation(F.Pedalier + FVector(S * L * FMath::Cos(BielaGiro), S * F.AnchoPedal, -S * L * FMath::Sin(BielaGiro)));
	}
	if (Ciclista->IsVisible() && (Delta == 0 || Ciclista->WasRecentlyRendered(.3f)))
	{
		PosaCiclista(Delta);
	}
}

/** De los ejes de la bici (x adelante, y a la derecha) a los del cuerpo (y adelante, x a la izquierda). */
static FVector AlCuerpo(const FVector& V)
{
	return FVector(-V.Y, V.X, V.Z);
}

void ALatinaSurBici::PosaCiclista(float Delta)
{
	Postura.AReposo();
	const FLatinaSurDosRuedas& F = Ficha();
	const float Encoge = FMath::Clamp(Cuerpo - float(Sitio.Z), -F.Aguanta, F.Aguanta);
	const bool bPedalea = F.bMotor || (Quiere.Y > .05f && !bAire);
	// De pie sobre los pedales si se deja ir deprisa, vuela o esprinta
	const float DePie = Quieto > .5f ? 0.f : F.bMotor ? (bAire ? .7f : 0.f) : (bAire || bEsprinta ? 1.f : (!bPedalea && Velocidad > 220 ? .8f : 0.f)) + FMath::Abs(Encoge) / 40;
	static const FQuat Nada = FQuat::Identity;
	const FVector Cadera = F.Sillin + FVector(-3 - 7 * DePie, 0, 11 + 13 * FMath::Min(DePie, 1.f) + Encoge * (DePie > 0 ? .75f : .25f)) + FVector(4, -5, -1) * Quieto;
	const FVector Transversal = AlCuerpo(FVector::RightVector);           // girar en positivo alrededor de este eje echa el cuerpo adelante
	auto Adelante = [&](float Grados) { return FQuat(Transversal, FMath::DegreesToRadians(Grados)); };
	Postura.Lleva(TEXT("pelvis"), AlCuerpo(Cadera));
	const float Echado = F.bMotor ? 11 + 15 * FMath::Clamp(Velocidad / 2600, 0.f, 1.f) + 12 * DePie - 6 * Quieto : 24 + 14 * DePie + (bEsprinta ? 6 : 0) - 14 * Quieto;
	Postura.Gira(TEXT("pelvis"), Adelante(Echado * .55f));
	Postura.Gira(TEXT("spine_01"), Adelante(Echado * .25f));
	Postura.Gira(TEXT("spine_02"), Adelante(Echado * .25f));
	Postura.Gira(TEXT("spine_03"), Adelante(Echado * .15f));
	const FQuat Vuelta(FVector::UpVector, FMath::DegreesToRadians(Giro * .55f));
	Postura.Gira(TEXT("neck_01"), Vuelta * Adelante(-Echado * .55f));
	Postura.Gira(TEXT("head"), Adelante(-Echado * .45f));
	for (int32 k = 0; k < 2; ++k)
	{
		const float S = k ? 1.f : -1.f;
		const FString L = k ? TEXT("_r") : TEXT("_l");
		const FVector Agarre = F.Direccion + Manillar->GetRelativeRotation().RotateVector(FVector(F.Puno.X, S * F.Puno.Y, F.Puno.Z));
		// La muñeca queda detrás y un poco por encima del puño
		Postura.Dobla(*(TEXT("upperarm") + L), *(TEXT("lowerarm") + L), *(TEXT("hand") + L), AlCuerpo(Agarre + FVector(-7.5f, 0, 4.5f)), AlCuerpo(FVector(-.25f, S * .9f, -.45f)));
		FVector Pie = Pedales[k]->GetRelativeLocation() + (F.bMotor ? FVector(-4, S * 1.5f, 9.5f) : FVector(-9, S * 1.5f, 10.5f));
		if (!k && Quieto > 0)
		{
			Pie = FMath::Lerp(Pie, FVector(4, F.bMotor ? -37 : -31, 13.3f), Quieto);
		}
		Postura.Dobla(*(TEXT("thigh") + L), *(TEXT("calf") + L), *(TEXT("foot") + L), AlCuerpo(Pie), AlCuerpo(FVector(1, S * .12f, .35f)));
		// El pie, llano sobre el pedal, con el talón algo caído en las bajadas
		const FVector Tobillo = Postura.Donde(*(TEXT("foot") + L)), Punta = Postura.Donde(*(TEXT("ball") + L));
		const FVector Quiero = AlCuerpo(FVector(1, S * .08f, -.52f));
		Postura.Gira(*(TEXT("foot") + L), FQuat::FindBetweenVectors(Punta - Tobillo, Quiero));
		const FVector Muneca = Postura.Donde(*(TEXT("hand") + L)), Nudillo = Postura.Donde(*(TEXT("middle_01") + L));
		Postura.Gira(*(TEXT("hand") + L), FQuat::FindBetweenVectors(Nudillo - Muneca, AlCuerpo(FVector(1, -S * .05f, -.32f))));
	}
	Postura.CierraManos(48);
	Postura.Aplica();
}

/** El casco va pegado al hueso de la cabeza: se mide con el cuerpo en reposo, de pie y mirando a +Y. */
void ALatinaSurBici::PonCasco()
{
	if (!Casco->GetStaticMesh() || !Ciclista->IsVisible())
	{
		return;
	}
	Postura.AReposo();
	Postura.Aplica();
	Ciclista->RefreshBoneTransforms();
	const FTransform Cabeza = Ciclista->GetSocketTransform(TEXT("head"), RTS_Component);
	const FTransform Puesto(FRotator(0, 90, 0), Cabeza.GetLocation() + FVector(0, 2.2f, 9.5f), FVector(1));
	Casco->AttachToComponent(Ciclista, FAttachmentTransformRules::KeepRelativeTransform, TEXT("head"));
	Casco->SetRelativeTransform(Puesto.GetRelativeTransform(Cabeza));
	Casco->SetVisibility(true);
}

bool ALatinaSurBici::Monta(ACharacter* Quien)
{
	AController* Mando = Quien ? Quien->GetController() : nullptr;
	if (!Mando || !EstaLibre())
	{
		return false;
	}
	Dentro = Quien;
	Metros = 0;
	Vuelos = Golpes = 0;
	SinMirar = 9;
	Ciclista->SetSkinnedAssetAndUpdate(Quien->GetMesh()->GetSkeletalMeshAsset());
	for (int32 k = 0; k < Quien->GetMesh()->GetNumMaterials(); ++k)
	{
		Ciclista->SetMaterial(k, Quien->GetMesh()->GetMaterial(k));
	}
	Postura.Empieza(Ciclista);
	Ciclista->SetVisibility(true);
	PonCasco();
	const FRotator Mirada = Mando->GetControlRotation();
	Quien->GetCharacterMovement()->StopMovementImmediately();
	Quien->GetCharacterMovement()->DisableMovement();
	Quien->SetActorEnableCollision(false);
	Quien->SetActorHiddenInGame(true);
	Quien->AttachToActor(this, FAttachmentTransformRules::KeepWorldTransform);
	Mando->Possess(this);
	Mando->SetControlRotation(Mirada);
	Coloca(0);
	return true;
}

void ALatinaSurBici::Baja(bool bYa)
{
	ACharacter* Quien = Dentro;
	AController* Mando = GetController();
	if (!Quien || !Mando || (!bYa && (bAire || FMath::Abs(Velocidad) > 260)))
	{
		return;
	}
	const float Alto = Quien->GetCapsuleComponent()->GetScaledCapsuleHalfHeight(), Ancho = Quien->GetCapsuleComponent()->GetScaledCapsuleRadius();
	const FRotator Hacia(0, Rumbo, 0);
	FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurBaja), false, this);
	Fuera.AddIgnoredActor(Quien);
	FVector Donde = Sitio + FVector(0, 0, Alto + 40);
	for (const FVector& Lado : {FVector(-10, -62, 0), FVector(-10, 62, 0), FVector(-125, 0, 0), FVector(125, 0, 0)})
	{
		const FVector Prueba = Sitio + Hacia.RotateVector(Lado);
		FHitResult Toca;
		if (GetWorld()->SweepSingleByChannel(Toca, Prueba + FVector(0, 0, Alto + 90), Prueba + FVector(0, 0, Alto - 90), FQuat::Identity, ECC_Pawn, FCollisionShape::MakeCapsule(Ancho, Alto), Fuera) && !Toca.bStartPenetrating && Toca.ImpactNormal.Z > .6f)
		{
			Donde = Toca.Location + FVector(0, 0, 2);
			break;
		}
	}
	Dentro = nullptr;
	Quiere = FVector2D::ZeroVector;
	bEsprinta = false;
	Velocidad = 0;
	Ciclista->SetVisibility(false);
	Casco->SetVisibility(false);
	if (Ficha().bMotor)
	{
		Motor(0);
	}
	const FRotator Mirada = Mando->GetControlRotation();
	Quien->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	Quien->SetActorLocationAndRotation(Donde, Hacia, false, nullptr, ETeleportType::TeleportPhysics);
	Quien->SetActorHiddenInGame(false);
	Quien->SetActorEnableCollision(true);
	Quien->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	Mando->Possess(Quien);
	Mando->SetControlRotation(Mirada);
	Inclina = -9;
	Coloca(0);
}

void ALatinaSurBici::Pilota(const TArray<FVector>& Linea, float VelocidadCrucero, USkeletalMesh* Vecino, bool bIda)
{
	bSoloIda = bIda;
	Ruta = Linea.Num() < 8 ? TArray<FVector>() : Linea;
	Quiere = FVector2D::ZeroVector;
	Crucero = VelocidadCrucero;
	Tramo = 0;
	for (int32 k = 1; k < Ruta.Num(); ++k)
	{
		Tramo = FVector::DistSquared2D(Ruta[k], Sitio) < FVector::DistSquared2D(Ruta[Tramo], Sitio) ? k : Tramo;
	}
	if (Vecino && !Dentro)
	{
		Ciclista->SetSkinnedAssetAndUpdate(Vecino);
		Ciclista->SetVisibility(Postura.Empieza(Ciclista));
		PonCasco();
	}
}

void ALatinaSurBici::SetupPlayerInputComponent(UInputComponent* Entrada)
{
	Super::SetupPlayerInputComponent(Entrada);
	const ULatinaSurControles* C = ULatinaSurControles::Dame();
	UEnhancedInputComponent* E = CastChecked<UEnhancedInputComponent>(Entrada);
	E->BindActionValueLambda(C->Mover, ETriggerEvent::Triggered, [this](const FInputActionValue& V) { Quiere = V.Get<FVector2D>(); });
	E->BindActionValueLambda(C->Mover, ETriggerEvent::Completed, [this](const FInputActionValue&) { Quiere = FVector2D::ZeroVector; });
	E->BindActionValueLambda(C->Mirar, ETriggerEvent::Triggered, [this](const FInputActionValue& V)
	{
		const FVector2D Eje = V.Get<FVector2D>();
		AddControllerYawInput(Eje.X);
		AddControllerPitchInput(Eje.Y);
		SinMirar = 0;
	});
	E->BindActionValueLambda(C->Correr, ETriggerEvent::Started, [this](const FInputActionValue&) { bEsprinta = true; });
	E->BindActionValueLambda(C->Correr, ETriggerEvent::Completed, [this](const FInputActionValue&) { bEsprinta = false; });
	E->BindActionValueLambda(C->Saltar, ETriggerEvent::Started, [this](const FInputActionValue&) { Salta(); });
	E->BindActionValueLambda(C->Usar, ETriggerEvent::Started, [this](const FInputActionValue&) { Baja(); });
	C->Comunes(E, this);
}

void ALatinaSurBici::PawnClientRestart()
{
	Super::PawnClientRestart();
	ULatinaSurControles::Dame()->Activa(GetController());
}
