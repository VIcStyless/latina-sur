#include "Juego/LatinaSurAgente.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimSequenceBase.h"
#include "Components/CapsuleComponent.h"
#include "AnimationRuntime.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"

ALatinaSurAgente::ALatinaSurAgente(const FObjectInitializer& Crea) : Super(Crea.SetDefaultSubobjectClass<ULatinaSurCuerpo>(ACharacter::MeshComponentName))
{
	PrimaryActorTick.bCanEverTick = true;
	GetCapsuleComponent()->InitCapsuleSize(34, 90);
	GetMesh()->SetRelativeLocationAndRotation(FVector(0, 0, -91), FRotator(0, -90, 0));
	UCharacterMovementComponent* M = GetCharacterMovement();
	M->bRunPhysicsWithNoController = true;
	M->bOrientRotationToMovement = true;
	M->RotationRate = FRotator(0, 480, 0);
	M->MaxWalkSpeed = 500;
	M->MaxStepHeight = 45;
	M->SetWalkableFloorAngle(48);
	AutoPossessAI = EAutoPossessAI::Disabled;
	bUseControllerRotationYaw = false;
	Armas = CreateDefaultSubobject<ULatinaSurArmas>(TEXT("Armas"));
	Gorra = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Gorra"));
	Gorra->SetupAttachment(GetMesh());
	Gorra->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}

ALatinaSurAgente* ALatinaSurAgente::Crea(UWorld* Mundo, const FVector& Suelo, float Hacia, int32 Bando, int32 Arma)
{
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	ALatinaSurAgente* A = Mundo->SpawnActor<ALatinaSurAgente>(Suelo + FVector(0, 0, 96), FRotator(0, Hacia, 0), P);
	if (!A)
	{
		return nullptr;
	}
	A->Bando = Bando;
	static const TCHAR* Cuerpos[] = {TEXT("h02"), TEXT("m03"), TEXT("h05"), TEXT("m06"), TEXT("h07"), TEXT("h03")};
	const FString Raiz = TEXT("/Game/LatinaSur/Generado/Personas/");
	USkeletalMesh* Malla = LoadObject<USkeletalMesh>(nullptr, *FString::Printf(TEXT("%sMallas/SK_%s"), *Raiz, Cuerpos[FMath::RandRange(0, 5)]));
	A->GetMesh()->SetSkeletalMeshAsset(Malla);
	if (UClass* Anima = LoadClass<UAnimInstance>(nullptr, *(Raiz + TEXT("Anim/ABP_Unarmed_LS.ABP_Unarmed_LS_C"))))
	{
		A->GetMesh()->SetAnimInstanceClass(Anima);
	}
	// El uniforme: la ropa de siempre, teñida; la piel, los ojos y el pelo, no
	for (int32 k = 0; Malla && k < A->GetMesh()->GetNumMaterials(); ++k)
	{
		UMaterialInterface* M = A->GetMesh()->GetMaterial(k);
		const FString Nombre = GetNameSafe(M).ToLower();
		const bool bCuerpo = Nombre.Contains(TEXT("piel")) || Nombre.Contains(TEXT("cuerpo")) || Nombre.Contains(TEXT("ojo")) || Nombre.Contains(TEXT("pelo")) || Nombre.Contains(TEXT("ceja")) || Nombre.Contains(TEXT("pest")) || Nombre.Contains(TEXT("body")) || Nombre.Contains(TEXT("eye")) || Nombre.Contains(TEXT("hair")) || Nombre.Contains(TEXT("teeth")) || Nombre.Contains(TEXT("barba"));
		if (M && !bCuerpo)
		{
			UMaterialInstanceDynamic* D = A->GetMesh()->CreateDynamicMaterialInstance(k, M);
			D->SetVectorParameterValue(TEXT("Tinte"), Bando == 0 ? (k % 2 ? FLinearColor(.05f, .13f, .17f) : FLinearColor(.03f, .07f, .10f)) : FLinearColor(.16f, .14f, .14f));
		}
	}
	if (Bando == 0)
	{
		A->Gorra->AttachToComponent(A->GetMesh(), FAttachmentTransformRules::KeepRelativeTransform, TEXT("head"));
		A->Gorra->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/LatinaSur/Generado/Modelos/SM_gorra"), nullptr, LOAD_NoWarn | LOAD_Quiet));
		// Se encaja con el cuerpo en reposo: a la altura de la frente y mirando hacia donde mira la malla (+Y)
		const FReferenceSkeleton& Huesos = Malla->GetRefSkeleton();
		if (const int32 H = Huesos.FindBoneIndex(TEXT("head")); H != INDEX_NONE)
		{
			const FTransform Hueso = FAnimationRuntime::GetComponentSpaceTransformRefPose(Huesos, H);
			const double Alto = Malla->GetBounds().Origin.Z + Malla->GetBounds().BoxExtent.Z;
			const FTransform Quiere(FRotator(0, 90, 0), FVector(Hueso.GetLocation().X, Hueso.GetLocation().Y + 1.5, Alto - 9.5));
			A->Gorra->SetRelativeTransform(Quiere.GetRelativeTransform(Hueso));
		}
	}
	A->Armas->Empieza(Cast<ULatinaSurCuerpo>(A->GetMesh()));
	if (Arma > 0)
	{
		A->Armas->Coge(Arma, 300);
		A->Armas->Saca(Arma);
	}
	return A;
}

/** Hacia dónde ir sin darse con lo que hay delante. */
FVector ALatinaSurAgente::Rodea(const FVector& Quiere) const
{
	const FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurAgente), false, this);
	const FCollisionObjectQueryParams Que(ECC_TO_BITFIELD(ECC_WorldStatic) | ECC_TO_BITFIELD(ECC_Vehicle));
	for (const float Gira : {0.f, 30.f, -30.f, 60.f, -60.f, 95.f, -95.f, 140.f, -140.f})
	{
		const FVector D = Quiere.RotateAngleAxis(Gira * (Desvio < 0 ? -1 : 1), FVector::UpVector);
		FHitResult Toca;
		if (!GetWorld()->SweepSingleByObjectType(Toca, GetActorLocation(), GetActorLocation() + D * 210, FQuat::Identity, Que, FCollisionShape::MakeSphere(32), Sin))
		{
			return D;
		}
	}
	return Quiere;
}

void ALatinaSurAgente::Tick(float Delta)
{
	Super::Tick(Delta);
	const APawn* Presa = UGameplayStatics::GetPlayerPawn(this, 0);
	if (bCaido || !Presa)
	{
		return;
	}
	ALatinaSurPolicia* Policia = ALatinaSurPolicia::Del(GetWorld());
	const FVector Aqui = GetActorLocation(), Alli = Presa->GetActorLocation();
	const double Dista = FVector::Dist(Aqui, Alli);
	if ((Mira -= Delta) <= 0)
	{
		Mira = .2f;
		FHitResult Toca;
		FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurAgenteVe), false, this);
		Sin.AddIgnoredActor(Presa);
		bVe = Dista < 7000 && !GetWorld()->LineTraceSingleByObjectType(Toca, Aqui + FVector(0, 0, 60), Alli + FVector(0, 0, 30), FCollisionObjectQueryParams(ECC_WorldStatic), Sin);
	}
	UCharacterMovementComponent* M = GetCharacterMovement();
	const bool bPolicia = Bando == 0;
	const bool bPersigue = (bPolicia ? Policia && Policia->Nivel() > 0 : !(Aguarda > 0 && Dista > Aguarda)) && !ALatinaSurPolicia::EnColegio(Alli);
	if (!bPersigue)
	{
		Armas->bApunta = false;
		M->MaxWalkSpeed = 170;
		M->bOrientRotationToMovement = true;
		if (bPolicia)
		{
			AddMovementInput(Rodea((Aqui - Alli).GetSafeNormal2D()), 1);
		}
		return;
	}
	Aguarda = 0;
	const bool bDispara = Armas->Cual > 0 && (bPolicia ? Policia->Dispara() : true);
	const bool bEnSitio = bVe && Dista < (bPolicia ? 2400 : 2900);
	if (bDispara && bEnSitio)
	{
		// Se planta, apunta y tira a ráfagas cortas; de lado, para no ser un blanco fijo
		Armas->bApunta = true;
		const FVector Blanco = Alli + FVector(0, 0, Presa->IsA<ALatinaSurCoche>() ? 20 : 25);
		const FRotator R = (Blanco - Aqui - FVector(0, 0, 45)).Rotation();
		CastChecked<ULatinaSurCuerpo>(GetMesh())->Mira = R;
		M->bOrientRotationToMovement = false;
		SetActorRotation(FMath::RInterpTo(GetActorRotation(), FRotator(0, R.Yaw, 0), Delta, 9));
		M->MaxWalkSpeed = 150;
		if ((Descansa -= Delta) < 0)
		{
			Descansa = FMath::FRandRange(1.2f, 3.f);
			Desvio = FMath::RandRange(-1, 1);
		}
		const FVector Lado = R.RotateVector(FVector(0, 1, 0)) * Desvio;
		if (Desvio != 0)
		{
			AddMovementInput(Rodea((Lado + (Dista > 1300 ? R.Vector() * .5 : FVector::ZeroVector)).GetSafeNormal2D()), 1);
		}
		if ((Tira -= Delta) < 0)
		{
			Tira = FMath::FRand() < .45f ? FMath::FRandRange(1.2f, 2.2f) : FMath::FRandRange(.28f, .5f);
			Armas->Ataca(Blanco, .12f + .2f * FMath::Clamp(1 - float(Dista) / 2500, 0.f, 1.f));
		}
		return;
	}
	Armas->bApunta = false;
	M->bOrientRotationToMovement = true;
	M->MaxWalkSpeed = Dista > 600 ? 560 : 470;
	const FVector Meta = bPolicia && !Policia->TeVen() ? Policia->Ultimo : Alli;
	FVector Hacia = (Meta - Aqui).GetSafeNormal2D();
	if (!bVe)
	{
		// Sin verlo, por la calle
		if ((Piensa -= Delta) <= 0)
		{
			Piensa = 2.5f;
			TArray<int32> Carriles;
			const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
			Camino.Reset();
			if (Red && FVector::Dist2D(Meta, Aqui) > 1500 && Red->Camino(Aqui, nullptr, Meta, Carriles))
			{
				Red->Traza(Carriles, Aqui, Meta, Camino);
				Paso = 1;
			}
		}
		while (Paso < Camino.Num() - 1 && FVector2D::Distance(Camino[Paso], FVector2D(Aqui)) < 350)
		{
			++Paso;
		}
		if (Camino.IsValidIndex(Paso))
		{
			Hacia = (FVector(Camino[Paso], Aqui.Z) - Aqui).GetSafeNormal2D();
		}
	}
	const float Alcance = Presa->IsA<ALatinaSurCoche>() ? 270 : 135;
	if (Dista < Alcance && bVe)
	{
		if (bPolicia)
		{
			if (Presa->GetVelocity().Size2D() < 260)
			{
				Policia->Agarra(Delta);
			}
		}
		else if ((Tira -= Delta) < 0)
		{
			Tira = FMath::FRandRange(.8f, 1.4f);
			Armas->Saca(0);
			Armas->Ataca(Alli);
		}
		if (!bPolicia && Dista < 105)
		{
			// A la distancia de un brazo, no encima
			M->bOrientRotationToMovement = false;
			M->MaxWalkSpeed = 190;
			AddMovementInput(-Hacia, 1);
		}
		SetActorRotation(FRotator(0, Hacia.Rotation().Yaw, 0));
		return;
	}
	Quieto = GetVelocity().Size2D() < 60 ? Quieto + Delta : 0;
	if (Quieto > .8f)
	{
		Quieto = 0;
		Desvio = -FMath::Sign(Desvio + .1f);
		Jump();
	}
	AddMovementInput(Rodea(Hacia), 1);
}

float ALatinaSurAgente::TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con)
{
	if (bCaido || ALatinaSurPolicia::EnColegio(GetActorLocation()))
	{
		return 0;
	}
	Vida -= Cuanto;
	Aguarda = 0;
	const bool bJugador = DeQuien && DeQuien->IsPlayerController();
	if (bJugador && Bando == 0)
	{
		ALatinaSurPolicia::Avisa(GetWorld(), ELatinaSurFalta::Agente, GetActorLocation());
	}
	const TCHAR* Raiz = TEXT("/Game/LatinaSur/Generado/Personas/Anim/");
	if (Vida <= 0)
	{
		bCaido = true;
		Armas->bApunta = false;
		GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		GetCharacterMovement()->DisableMovement();
		static const TCHAR* Caidas[] = {TEXT("Front_01"), TEXT("Front_02"), TEXT("Back_01")};
		if (UAnimSequenceBase* A = LoadObject<UAnimSequenceBase>(nullptr, *FString::Printf(TEXT("%sMM_Death_%s_LS"), Raiz, Caidas[FMath::RandRange(0, 2)]), nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			GetMesh()->PlayAnimation(A, false);
		}
		SetLifeSpan(45);
	}
	return Cuanto;
}
