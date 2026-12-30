#include "Juego/LatinaSurPersonaje.h"

#include "Animation/AnimInstance.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "EngineUtils.h"
#include "EnhancedInputComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputActionValue.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Juego/LatinaSurAgente.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurControles.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurPartida.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurSonido.h"
#include "UObject/ConstructorHelpers.h"

ALatinaSurPersonaje::ALatinaSurPersonaje(const FObjectInitializer& Crea)
	: Super(Crea.SetDefaultSubobjectClass<ULatinaSurCuerpo>(ACharacter::MeshComponentName))
{
	Armas = CreateDefaultSubobject<ULatinaSurArmas>(TEXT("Armas"));
	GetCapsuleComponent()->InitCapsuleSize(36.f, 92.f);
	bUseControllerRotationPitch = false;
	bUseControllerRotationYaw = false;
	bUseControllerRotationRoll = false;

	UCharacterMovementComponent* Mueve = GetCharacterMovement();
	Mueve->bOrientRotationToMovement = true;
	Mueve->RotationRate = FRotator(0, 540, 0);
	Mueve->JumpZVelocity = 460.f;
	Mueve->AirControl = 0.25f;
	Mueve->MaxWalkSpeed = Trotando;
	Mueve->MinAnalogWalkSpeed = 20.f;
	Mueve->BrakingDecelerationWalking = 1600.f;
	Mueve->BrakingDecelerationFalling = 1200.f;
	// Sube bordillos y peldaños sueltos, y las cuestas de los parques; los muros, no
	Mueve->MaxStepHeight = 45.f;
	Mueve->SetWalkableFloorAngle(48.f);

	Brazo = CreateDefaultSubobject<USpringArmComponent>(TEXT("Brazo"));
	Brazo->SetupAttachment(RootComponent);
	Brazo->TargetArmLength = 340.f;
	Brazo->SocketOffset = FVector(0, 45, 62);
	Brazo->bUsePawnControlRotation = true;
	Brazo->bEnableCameraLag = true;
	Brazo->CameraLagSpeed = 14.f;
	Brazo->ProbeSize = 14.f;
	Camara = CreateDefaultSubobject<UCameraComponent>(TEXT("Camara"));
	Camara->SetupAttachment(Brazo, USpringArmComponent::SocketName);
	Camara->FieldOfView = 78.f;

	static ConstructorHelpers::FObjectFinder<USkeletalMesh> Cuerpo(TEXT("/Game/LatinaSur/Generado/Personas/Mallas/SK_p01"));
	static ConstructorHelpers::FClassFinder<UAnimInstance> Animacion(TEXT("/Game/LatinaSur/Generado/Personas/Anim/ABP_Unarmed_LS"));
	GetMesh()->SetRelativeLocationAndRotation(FVector(0, 0, -93), FRotator(0, -90, 0));
	if (Cuerpo.Succeeded())
	{
		GetMesh()->SetSkeletalMeshAsset(Cuerpo.Object);
	}
	if (Animacion.Succeeded())
	{
		GetMesh()->SetAnimInstanceClass(Animacion.Class);
	}
}

void ALatinaSurPersonaje::SetupPlayerInputComponent(UInputComponent* Entrada)
{
	Super::SetupPlayerInputComponent(Entrada);
	const ULatinaSurControles* C = ULatinaSurControles::Dame();
	UEnhancedInputComponent* E = CastChecked<UEnhancedInputComponent>(Entrada);
	E->BindAction(C->Mover, ETriggerEvent::Triggered, this, &ALatinaSurPersonaje::AlMover);
	E->BindAction(C->Mirar, ETriggerEvent::Triggered, this, &ALatinaSurPersonaje::AlMirar);
	E->BindActionValueLambda(C->Saltar, ETriggerEvent::Started, [this](const FInputActionValue&)
	{
		if (!Trepa())
		{
			Jump();
		}
	});
	E->BindActionValueLambda(C->Apuntar, ETriggerEvent::Started, [this](const FInputActionValue&) { Apunta(true); });
	E->BindActionValueLambda(C->Apuntar, ETriggerEvent::Completed, [this](const FInputActionValue&) { Apunta(false); });
	E->BindActionValueLambda(C->Atacar, ETriggerEvent::Started, [this](const FInputActionValue&) { Ataca(true); });
	E->BindActionValueLambda(C->Atacar, ETriggerEvent::Completed, [this](const FInputActionValue&) { Ataca(false); });
	E->BindActionValueLambda(C->Recargar, ETriggerEvent::Started, [this](const FInputActionValue&) { Armas->Recarga(); });
	E->BindActionValueLambda(C->ArmaSiguiente, ETriggerEvent::Started, [this](const FInputActionValue&) { Armas->Siguiente(1); });
	E->BindActionValueLambda(C->ArmaAnterior, ETriggerEvent::Started, [this](const FInputActionValue&) { Armas->Siguiente(-1); });
	for (int32 k = 0; k < C->Sacar.Num(); ++k)
	{
		E->BindActionValueLambda(C->Sacar[k], ETriggerEvent::Started, [this, k](const FInputActionValue&) { Armas->Saca(k); });
	}
	E->BindAction(C->Saltar, ETriggerEvent::Completed, this, &ACharacter::StopJumping);
	E->BindActionValueLambda(C->Correr, ETriggerEvent::Started, [this](const FInputActionValue&) { bCorre = true; PonVelocidad(); });
	E->BindActionValueLambda(C->Correr, ETriggerEvent::Completed, [this](const FInputActionValue&) { bCorre = false; PonVelocidad(); });
	E->BindActionValueLambda(C->Pasear, ETriggerEvent::Started, [this](const FInputActionValue&) { bPasea = !bPasea; PonVelocidad(); });
	E->BindActionValueLambda(C->Usar, ETriggerEvent::Started, [this](const FInputActionValue&) { Usa(); });
	C->Comunes(E, this);
}

void ALatinaSurPersonaje::PawnClientRestart()
{
	Super::PawnClientRestart();
	ULatinaSurControles::Dame()->Activa(GetController());
}

void ALatinaSurPersonaje::BeginPlay()
{
	Super::BeginPlay();
	Armas->Empieza(Cuerpo());
	Tela = NewObject<UStaticMeshComponent>(this);
	Tela->SetupAttachment(GetRootComponent());
	Tela->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/LatinaSur/Generado/Modelos/SM_paracaidas"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	Tela->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Tela->SetRelativeLocation(FVector(0, 0, 40));
	Tela->SetVisibility(false);
	Tela->RegisterComponent();
}

ULatinaSurCuerpo* ALatinaSurPersonaje::Cuerpo() const
{
	return Cast<ULatinaSurCuerpo>(GetMesh());
}

void ALatinaSurPersonaje::Encarna(const FLatinaSurProtagonista& Quien)
{
	if (USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Personas/Mallas/SK_%s"), Quien.Malla)))
	{
		GetMesh()->EmptyOverrideMaterials();
		GetMesh()->SetSkeletalMeshAsset(M);
	}
	Ligereza = Quien.Corre;
	Aguante = Quien.Aguante;
	Aliento = 100;
	bCansado = false;
	PonVelocidad();
}

void ALatinaSurPersonaje::Levanta()
{
	Vida = 100;
	Aliento = 100;
	bParacaidas = false;
	Tela->SetVisibility(false);
	GetCharacterMovement()->GravityScale = 1;
	GetCharacterMovement()->SetMovementMode(MOVE_Walking);
}

void ALatinaSurPersonaje::AbreParacaidas(const FVector& Velocidad)
{
	bParacaidas = true;
	Tela->SetVisibility(true);
	GetCharacterMovement()->Velocity = Velocidad.GetClampedToMaxSize2D(1200);
	GetCharacterMovement()->GravityScale = .5f;
	GetCharacterMovement()->AirControl = 1;
	ULatinaSurSonido::Suena(this, TEXT("tela"), GetActorLocation(), 1);
}

void ALatinaSurPersonaje::Landed(const FHitResult& Toca)
{
	const float Cae = float(-GetCharacterMovement()->Velocity.Z);
	Super::Landed(Toca);
	if (bParacaidas)
	{
		bParacaidas = false;
		Tela->SetVisibility(false);
		GetCharacterMovement()->GravityScale = 1;
		GetCharacterMovement()->AirControl = .25f;
	}
	else if (Cae > 1250)
	{
		TakeDamage((Cae - 1250) * .16f, FDamageEvent(), nullptr, this);
	}
}

float ALatinaSurPersonaje::TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con)
{
	if (Vida <= 0 || bIntocable || ALatinaSurPolicia::EnColegio(GetActorLocation()))
	{
		return 0;
	}
	Vida = FMath::Max(0.f, Vida - Cuanto * (Con == this ? 1.f : .42f));
	Curado = 0;
	if (Vida <= 0)
	{
		if (ALatinaSurMando* M = Cast<ALatinaSurMando>(GetController()))
		{
			M->Herido();
		}
	}
	return Cuanto;
}

void ALatinaSurPersonaje::Apunta(bool bSi)
{
	bQuiereApuntar = bSi;
}

void ALatinaSurPersonaje::Ataca(bool bSi)
{
	bAtaca = bSi;
	if (bSi)
	{
		if (Armas->Cual > 0)
		{
			Alzada = 1.6f;                       // aunque no se apunte, el arma sube y se queda arriba un momento
		}
		else
		{
			SetActorRotation(FRotator(0, GetControlRotation().Yaw, 0));
			Armas->Ataca(PuntoDeMira());
		}
	}
}

FVector ALatinaSurPersonaje::PuntoDeMira()
{
	const FVector Ojo = Camara->GetComponentLocation(), D = GetControlRotation().Vector();
	// Se empieza a mirar a la altura del cuerpo, para no apuntar a lo que hay entre la cámara y él
	const FVector Desde = Ojo + D * FMath::Max(0.0, FVector::DotProduct(GetActorLocation() - Ojo, D) + 40);
	FHitResult Toca;
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurMira), true, this);
	const FCollisionObjectQueryParams Que(ECC_TO_BITFIELD(ECC_WorldStatic) | ECC_TO_BITFIELD(ECC_WorldDynamic) | ECC_TO_BITFIELD(ECC_Pawn) | ECC_TO_BITFIELD(ECC_Vehicle) | ECC_TO_BITFIELD(ECC_PhysicsBody));
	const bool bDa = GetWorld()->LineTraceSingleByObjectType(Toca, Desde, Desde + D * 20000, Que, Sin);
	const ALatinaSurAgente* A = bDa ? Cast<ALatinaSurAgente>(Toca.GetActor()) : nullptr;
	bEnemigoEnMira = A && !A->bCaido;
	return bDa ? FVector(Toca.ImpactPoint) : Desde + D * 20000;
}

bool ALatinaSurPersonaje::Trepa()
{
	if (Trepando >= 0)
	{
		return true;
	}
	const FVector Pie = GetActorLocation() - FVector(0, 0, 92), F = GetActorForwardVector();
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurTrepa), false, this);
	FHitResult Muro, Borde;
	if (!GetWorld()->SweepSingleByChannel(Muro, Pie + FVector(0, 0, 118), Pie + FVector(0, 0, 118) + F * 105, GetActorQuat(), ECC_Pawn, FCollisionShape::MakeBox(FVector(8, 18, 62)), Sin) || Muro.bStartPenetrating || FMath::Abs(Muro.ImpactNormal.Z) > .5)
	{
		return false;
	}
	const FVector Encima(Muro.Location.X + F.X * 34, Muro.Location.Y + F.Y * 34, 0);
	if (!GetWorld()->SweepSingleByChannel(Borde, FVector(Encima.X, Encima.Y, Pie.Z + 262), FVector(Encima.X, Encima.Y, Pie.Z + 52), FQuat::Identity, ECC_Pawn, FCollisionShape::MakeSphere(12), Sin) || Borde.bStartPenetrating || Borde.ImpactNormal.Z < .7)
	{
		return false;
	}
	const float Alto = float(Borde.ImpactPoint.Z - Pie.Z);
	const FVector Queda(Encima.X, Encima.Y, Borde.ImpactPoint.Z + 95);
	if (Alto < 52 || Alto > 235 || GetWorld()->OverlapBlockingTestByChannel(Queda + FVector(0, 0, 4), FQuat::Identity, ECC_Pawn, FCollisionShape::MakeCapsule(30, 88), Sin))
	{
		return false;
	}
	TrepaDe = GetActorLocation();
	TrepaA = Queda;
	Trepando = 0;
	TrepaDura = .3f + Alto * .0026f;
	GetCharacterMovement()->StopMovementImmediately();
	GetCharacterMovement()->SetMovementMode(MOVE_Flying);
	return true;
}

void ALatinaSurPersonaje::Tick(float Delta)
{
	Super::Tick(Delta);
	UCharacterMovementComponent* Mueve = GetCharacterMovement();
	const APlayerController* Mando = GetController<APlayerController>();
	if (Trepando >= 0)
	{
		// Primero arriba y luego adelante, agarrado al borde
		Trepando += Delta / TrepaDura;
		const float T = FMath::Min(Trepando, 1.f), Sube = FMath::InterpEaseOut(0.f, 1.f, FMath::Min(1.f, T / .72f), 1.7f), Pasa = FMath::SmoothStep(.5f, 1.f, T);
		SetActorLocation(FVector(FMath::Lerp(TrepaDe.X, TrepaA.X, double(Pasa)), FMath::Lerp(TrepaDe.Y, TrepaA.Y, double(Pasa)), FMath::Lerp(TrepaDe.Z, TrepaA.Z, double(Sube))), false, nullptr, ETeleportType::TeleportPhysics);
		if (Trepando >= 1)
		{
			Trepando = -1;
			Mueve->SetMovementMode(MOVE_Falling);
		}
		return;
	}
	if (bParacaidas)
	{
		Mueve->Velocity.Z = FMath::Max(Mueve->Velocity.Z, -560);
		Tela->SetWorldRotation(FRotator(0, GetActorRotation().Yaw, 3 * FMath::Sin(GetWorld()->GetTimeSeconds() * 1.4f)));
	}
	// Aliento y heridas
	const bool bGasta = bCorre && !bCansado && Mueve->Velocity.SizeSquared2D() > FMath::Square(520.f) && Mueve->IsMovingOnGround();
	Aliento = FMath::Clamp(Aliento + (bGasta ? -8.5f / Aguante : 15.f) * Delta, 0.f, 100.f);
	if (bCansado != (bCansado ? Aliento < 22 : Aliento <= 0))
	{
		bCansado = !bCansado;
		PonVelocidad();
	}
	if (const float V = Mueve->Velocity.Size2D(); V > 60 && Mueve->IsMovingOnGround() && (Pisada += V * Delta) > FMath::GetMappedRangeValueClamped(FVector2f(170, 720), FVector2f(78, 150), V))
	{
		Pisada = 0;
		ULatinaSurSonido::Suena(this, TEXT("pisada"), GetActorLocation() - FVector(0, 0, 85), FMath::GetMappedRangeValueClamped(FVector2f(170, 720), FVector2f(.10f, .34f), V), FMath::FRandRange(.9f, 1.1f));
	}
	Curado += Delta;
	if (Vida > 0 && Vida < 55 && Curado > 6)
	{
		Vida = FMath::Min(55.f, Vida + 4 * Delta);
	}
	// Apuntar: el cuerpo encara la cámara y esta se acerca al hombro
	Alzada = FMath::Max(0.f, Alzada - Delta);
	const bool bApunta = Mando && Armas->Cual > 0 && (bQuiereApuntar || Alzada > 0) && !bParacaidas && !ALatinaSurPolicia::EnColegio(GetActorLocation());
	if (Armas->bApunta != bApunta)
	{
		Armas->bApunta = bApunta;
		Mueve->bOrientRotationToMovement = !bApunta;
		PonVelocidad();
	}
	const bool bCerca = bApunta && bQuiereApuntar;
	Brazo->TargetArmLength = FMath::FInterpTo(Brazo->TargetArmLength, bCerca ? 165.f : 340.f, Delta, 11);
	Brazo->SocketOffset = FMath::VInterpTo(Brazo->SocketOffset, bCerca ? FVector(0, 58, 56) : FVector(0, 45, 62), Delta, 11);
	Camara->SetFieldOfView(FMath::FInterpTo(Camara->FieldOfView, bCerca ? 60.f : 78.f, Delta, 11));
	bEnemigoEnMira = false;
	if (bApunta)
	{
		const FVector Punto = PuntoDeMira();
		SetActorRotation(FMath::RInterpTo(GetActorRotation(), FRotator(0, GetControlRotation().Yaw, 0), Delta, 16));
		Cuerpo()->Mira = (Punto - (GetActorLocation() + FVector(0, 0, 52))).Rotation();
		if (bAtaca && Cuerpo()->Apunta > .8f && Armas->Ataca(Punto, bCerca ? 1.8f : .8f))
		{
			Alzada = FMath::Max(Alzada, 1.4f);
			AddControllerPitchInput(-.12f * (Armas->Arma().bLarga ? .8f : 1.4f));
			if (!Armas->Arma().bAuto)
			{
				bAtaca = false;
			}
		}
	}
	// contra una pared la cámara se pega al cuerpo: mejor no verlo que verlo por dentro
	const bool bEncima = IsLocallyControlled() && FVector::DistSquared(Camara->GetComponentLocation(), GetActorLocation() + FVector(0, 0, 45)) < FMath::Square(95.f);
	if (bEncima != bCamaraEncima)
	{
		bCamaraEncima = bEncima;
		GetMesh()->SetOwnerNoSee(bEncima);
	}
}

FString ALatinaSurPersonaje::QueTapaLaCamara() const
{
	const FVector Desde = Brazo->GetComponentLocation();
	const FRotator Giro = GetControlRotation();
	const FVector Hasta = Desde - Giro.Vector() * Brazo->TargetArmLength + FRotationMatrix(Giro).TransformVector(Brazo->SocketOffset);
	FHitResult Toca;
	FCollisionQueryParams Fuera(SCENE_QUERY_STAT(LatinaSurCamara), false, this);
	if (!GetWorld()->SweepSingleByChannel(Toca, Desde, Hasta, FQuat::Identity, Brazo->ProbeChannel, FCollisionShape::MakeSphere(Brazo->ProbeSize), Fuera))
	{
		return TEXT("nada");
	}
	return FString::Printf(TEXT("%s a %.0f cm"), *GetNameSafe(Toca.GetComponent()), Toca.Distance);
}

ALatinaSurBici* ALatinaSurPersonaje::BiciCerca() const
{
	ALatinaSurBici* Mejor = nullptr;
	double Minimo = FMath::Square(230.0);
	for (TActorIterator<ALatinaSurBici> It(GetWorld()); It; ++It)
	{
		const double D = FVector::DistSquared(It->GetActorLocation(), GetActorLocation() - FVector(0, 0, 92));
		if (D < Minimo && It->EstaLibre())
		{
			Minimo = D;
			Mejor = *It;
		}
	}
	return Mejor;
}

ALatinaSurAvion* ALatinaSurPersonaje::AvionCerca() const
{
	for (TActorIterator<ALatinaSurAvion> It(GetWorld()); It; ++It)
	{
		if (It->EstaLibre() && It->EnTierra() && FVector::DistSquared(It->GetActorLocation(), GetActorLocation()) < FMath::Square(430.0))
		{
			return *It;
		}
	}
	return nullptr;
}

FLatinaSurHallado ALatinaSurPersonaje::CocheCerca() const
{
	const ALatinaSurTrafico* T = ALatinaSurTrafico::Del(GetWorld());
	return T ? T->Busca(GetActorLocation() - FVector(0, 0, 60), 165) : FLatinaSurHallado();
}

FString ALatinaSurPersonaje::QueHay() const
{
	if (Trepando >= 0 || !GetCharacterMovement()->IsMovingOnGround())
	{
		return FString();
	}
	if (const ALatinaSurBici* B = BiciCerca())
	{
		return FString(TEXT("E    ")) + B->Ficha().Rotulo;
	}
	if (const ALatinaSurAvion* A = AvionCerca())
	{
		return FString::Printf(TEXT("E    Subir a la %s"), A->Ficha().Rotulo);
	}
	if (const FLatinaSurHallado H = CocheCerca())
	{
		const int32 M = H.Coche ? H.Coche->Modelo : ALatinaSurCoche::Cual(H.Modelo);
		return TEXT("E    ") + (ALatinaSurCoche::Fichas().IsValidIndex(M) ? ALatinaSurCoche::Fichas()[M].Rotulo : FString(TEXT("Subir al coche")));
	}
	return FString();
}

bool ALatinaSurPersonaje::Usa()
{
	if (Trepando >= 0 || bParacaidas)
	{
		return false;
	}
	if (ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld()); M && M->Toca())
	{
		return true;
	}
	bCorre = bAtaca = bQuiereApuntar = false;
	Alzada = 0;
	Armas->bApunta = false;
	GetCharacterMovement()->bOrientRotationToMovement = true;
	PonVelocidad();
	if (ALatinaSurBici* Bici = BiciCerca())
	{
		return Bici->Monta(this);
	}
	if (ALatinaSurAvion* Avion = AvionCerca())
	{
		return Avion->Monta(this);
	}
	if (const FLatinaSurHallado H = CocheCerca())
	{
		ALatinaSurCoche* Coche = H.Coche;
		if (!Coche)
		{
			Coche = ALatinaSurTrafico::Del(GetWorld())->Despierta(H.Fila, H.Cual);
			// Un coche aparcado es de alguien: si hay quien mire, llama
			if (const ALatinaSurGente* G = ALatinaSurGente::Del(GetWorld()); Coche && G && G->Testigos(GetActorLocation(), 1800) > 1)
			{
				ALatinaSurPolicia::Avisa(GetWorld(), ELatinaSurFalta::Robo, GetActorLocation());
			}
		}
		return Coche && Coche->Monta(this);
	}
	return false;
}

void ALatinaSurPersonaje::PonVelocidad()
{
	GetCharacterMovement()->MaxWalkSpeed = Armas && Armas->bApunta ? 230.f : (bCorre && !bCansado ? Corriendo * Ligereza : bPasea ? Andando : Trotando * FMath::Lerp(1.f, Ligereza, .5f));
}

void ALatinaSurPersonaje::AlMover(const FInputActionValue& Valor)
{
	if (Trepando >= 0)
	{
		return;
	}
	const FVector2D Eje = Valor.Get<FVector2D>();
	const FRotationMatrix Giro(FRotator(0, GetControlRotation().Yaw, 0));
	AddMovementInput(Giro.GetUnitAxis(EAxis::X), Eje.Y);
	AddMovementInput(Giro.GetUnitAxis(EAxis::Y), Eje.X);
}

void ALatinaSurPersonaje::AlMirar(const FInputActionValue& Valor)
{
	const FVector2D Eje = Valor.Get<FVector2D>() * (Armas->bApunta && bQuiereApuntar ? .55 : 1.);
	AddControllerYawInput(Eje.X);
	AddControllerPitchInput(Eje.Y);
}
