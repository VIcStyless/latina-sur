#include "Juego/LatinaSurArmas.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimSequenceBase.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurEfectos.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurSonido.h"

const TArray<FLatinaSurArma>& ULatinaSurArmas::Todas()
{
	static const TArray<FLatinaSurArma> Lista = {
		{TEXT("Puños"), TEXT(""), 26, .52f, 130, 0, 0, 0, false, false, FVector::ZeroVector},
		{TEXT("Pistola"), TEXT("/Game/Weapons/Pistol/Meshes/SM_Pistol"), 34, .19f, 9000, .9f, 1.5f, 15, false, false, FVector(0, 22, 9)},
		{TEXT("Fusil"), TEXT("/Game/Weapons/Rifle/Meshes/SM_Rifle"), 30, .105f, 18000, 1.3f, 2.2f, 30, true, true, FVector(0, 58, 10)},
	};
	return Lista;
}

// --- El cuerpo que apunta -------------------------------------------------------------------------------------------

/** Dos huesos que llegan a una meta doblando por el lado de Polo. */
static void Dobla(TArray<FTransform>& T, int32 A, int32 B, int32 C, const FVector& Meta, const FVector& Polo, float Peso)
{
	const FVector P0 = T[A].GetLocation(), P1 = T[B].GetLocation(), P2 = T[C].GetLocation();
	const FVector Quiere = FMath::Lerp(P2, Meta, double(Peso));
	const double L1 = FVector::Dist(P0, P1), L2 = FVector::Dist(P1, P2), D = FMath::Clamp(FVector::Dist(P0, Quiere), 1., (L1 + L2) * .999);
	const FVector U = (Quiere - P0).GetSafeNormal();
	const double Cos = FMath::Clamp((L1 * L1 + D * D - L2 * L2) / (2 * L1 * D), -1., 1.);
	const FVector Codo0 = (P1 - P0) - U * FVector::DotProduct(P1 - P0, U);
	const FVector V = FMath::Lerp(Codo0.GetSafeNormal(), (Polo - U * FVector::DotProduct(Polo, U)).GetSafeNormal(), double(Peso)).GetSafeNormal();
	const FVector N1 = P0 + U * (L1 * Cos) + V * (L1 * FMath::Sqrt(FMath::Max(0., 1 - Cos * Cos)));
	const FVector N2 = P0 + U * D;
	const FQuat Q1 = FQuat::FindBetweenVectors(P1 - P0, N1 - P0);
	T[A].SetRotation(Q1 * T[A].GetRotation());
	const FQuat Q2 = FQuat::FindBetweenVectors(P2 - P1, N2 - N1);
	T[B].SetRotation(Q2 * T[B].GetRotation());
	T[B].SetLocation(N1);
	T[C].SetLocation(N2);
}

void ULatinaSurCuerpo::FinalizeBoneTransform()
{
	const FReferenceSkeleton* Huesos = GetSkinnedAsset() ? &GetSkinnedAsset()->GetRefSkeleton() : nullptr;
	if (Huesos && Apunta > .01f)
	{
		TArray<FTransform>& T = GetEditableComponentSpaceTransforms();
		if (T.Num() == Huesos->GetNum())
		{
			auto H = [&](const TCHAR* N) { return Huesos->FindBoneIndex(N); };
			// Gira un hueso y arrastra a todo lo que cuelga de él
			auto Gira = [&](int32 Raiz, const FQuat& Q)
			{
				if (Raiz == INDEX_NONE)
				{
					return;
				}
				const FVector Eje = T[Raiz].GetLocation();
				TArray<bool, TInlineAllocator<256>> Suyo;
				Suyo.Init(false, T.Num());
				Suyo[Raiz] = true;
				for (int32 k = Raiz; k < T.Num(); ++k)
				{
					const int32 P = Huesos->GetParentIndex(k);
					Suyo[k] = Suyo[k] || (P != INDEX_NONE && Suyo[P]);
					if (Suyo[k])
					{
						T[k].SetLocation(Eje + Q.RotateVector(T[k].GetLocation() - Eje));
						T[k].SetRotation(Q * T[k].GetRotation());
					}
				}
			};
			// En el espacio del cuerpo se mira hacia +Y y la derecha es -X
			const FVector Frente = GetComponentTransform().InverseTransformVectorNoScale(Mira.Vector()).GetSafeNormal();
			const float Yaw = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(float(-Frente.X), float(Frente.Y))), -85.f, 85.f) * Apunta;
			const float Pitch = FMath::Clamp(FMath::RadiansToDegrees(FMath::Asin(float(Frente.Z))), -55.f, 55.f) * Apunta;
			const FQuat GY(FVector::UpVector, FMath::DegreesToRadians(Yaw / 3)), GP(FVector(1, 0, 0), FMath::DegreesToRadians(Pitch / 3));
			for (const TCHAR* N : {TEXT("spine_01"), TEXT("spine_02"), TEXT("spine_03")})
			{
				Gira(H(N), GY * GP);
			}
			const FVector F = Frente, D = FVector::CrossProduct(F, FVector::UpVector).GetSafeNormal(), Z = FVector::CrossProduct(D, F).GetSafeNormal();
			const int32 Cuello = H(TEXT("neck_01"));
			const FVector Hombros = Cuello != INDEX_NONE ? T[Cuello].GetLocation() : FVector(0, 0, 150);
			const float Atras = Retroceso * (bLarga ? 3.5f : 5.f);
			const FVector Derecha = Hombros + F * ((bLarga ? 27.f : 47.f) - Atras) + D * (bLarga ? 13.f : 5.f) + Z * ((bLarga ? -11.f : -3.f) + Retroceso * 2);
			const FVector Izquierda = bLarga ? Hombros + F * (55 - Atras) + D * 2 + Z * -8 : Derecha + D * -5 + Z * -3 + F * 1;
			Dobla(T, H(TEXT("upperarm_r")), H(TEXT("lowerarm_r")), H(TEXT("hand_r")), Derecha, D * .6 - FVector::UpVector, Apunta);
			Dobla(T, H(TEXT("upperarm_l")), H(TEXT("lowerarm_l")), H(TEXT("hand_l")), Izquierda, D * -.6 - FVector::UpVector, Apunta);
			// Las manos siguen al arma
			for (int32 k = 0; k < 2; ++k)
			{
				const int32 M = H(k ? TEXT("hand_l") : TEXT("hand_r")), Dedo = H(k ? TEXT("middle_01_l") : TEXT("middle_01_r")), Pulgar = H(k ? TEXT("index_01_l") : TEXT("index_01_r"));
				if (M == INDEX_NONE || Dedo == INDEX_NONE || Pulgar == INDEX_NONE)
				{
					continue;
				}
				// Los dedos no se han movido con el brazo: se llevan ahora, desde su sitio respecto a la mano en la postura de referencia
				const TArray<FTransform>& Ref = Huesos->GetRefBonePose();
				for (int32 j = M + 1; j < T.Num(); ++j)
				{
					int32 P = j;
					while (P > M)
					{
						P = Huesos->GetParentIndex(P);
					}
					if (P == M)
					{
						FTransform L = Ref[j];
						if (!bLarga || k == 0)
						{
							L.SetRotation(L.GetRotation());
						}
						T[j] = L * T[Huesos->GetParentIndex(j)];
					}
				}
				const FVector A = (T[Dedo].GetLocation() - T[M].GetLocation()).GetSafeNormal(), B = (T[Pulgar].GetLocation() - T[Dedo].GetLocation()).GetSafeNormal();
				const FMatrix De = FRotationMatrix::MakeFromXZ(A, B);
				const FVector Punta = k && bLarga ? (F * .35 + D * .9 + Z * .25).GetSafeNormal() : (F * .93 - Z * .32 + D * (k ? .16 : -.12)).GetSafeNormal();
				const FMatrix A2 = FRotationMatrix::MakeFromXZ(Punta, Z);
				const FQuat Q = FQuat(A2) * FQuat(De).Inverse();
				Gira(M, FQuat::Slerp(FQuat::Identity, Q, Apunta));
			}
			Mano = FTransform(FRotationMatrix::MakeFromYZ(F, Z).ToQuat(), T[H(TEXT("hand_r"))].GetLocation() + F * 8 + Z * 1.5);
		}
	}
	Super::FinalizeBoneTransform();
}

// --- Las armas ------------------------------------------------------------------------------------------------------

ULatinaSurArmas::ULatinaSurArmas()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostUpdateWork;
}

void ULatinaSurArmas::Empieza(ULatinaSurCuerpo* QueCuerpo)
{
	Cuerpo = QueCuerpo;
	Hierro = NewObject<UStaticMeshComponent>(GetOwner());
	Hierro->SetupAttachment(Cuerpo);
	Hierro->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Hierro->SetVisibility(false);
	Hierro->RegisterComponent();
	Fogonazo = NewObject<UPointLightComponent>(GetOwner());
	Fogonazo->SetupAttachment(Hierro);
	Fogonazo->SetIntensityUnits(ELightUnits::Candelas);
	Fogonazo->SetIntensity(2500);
	Fogonazo->SetAttenuationRadius(700);
	Fogonazo->SetLightColor(FLinearColor(1, .72f, .36f));
	Fogonazo->SetCastShadows(false);
	Fogonazo->SetVisibility(false);
	Fogonazo->RegisterComponent();
}

void ULatinaSurArmas::Coge(int32 X, int32 N)
{
	if (Todas().IsValidIndex(X) && X > 0)
	{
		if (!bSuya[X])
		{
			bSuya[X] = true;
			EnCargador[X] = FMath::Min(N, Todas()[X].Cargador);
			N -= EnCargador[X];
		}
		Balas[X] = FMath::Min(Balas[X] + N, 360);
	}
}

void ULatinaSurArmas::Saca(int32 X)
{
	if (!Todas().IsValidIndex(X) || !Tiene(X) || !Cuerpo)
	{
		return;
	}
	Cual = X;
	Falta = .25f;
	bRecarga = false;
	Hierro->SetStaticMesh(X ? LoadObject<UStaticMesh>(nullptr, Arma().Malla) : nullptr);
	Fogonazo->SetRelativeLocation(Arma().Boca);
	Cuerpo->bLarga = Arma().bLarga;
}

void ULatinaSurArmas::Siguiente(int32 Paso)
{
	for (int32 k = 1; k <= Todas().Num(); ++k)
	{
		const int32 X = (Cual + Paso * k + Todas().Num() * 4) % Todas().Num();
		if (Tiene(X))
		{
			Saca(X);
			return;
		}
	}
}

void ULatinaSurArmas::Recarga()
{
	if (Cual && Falta <= 0 && EnCargador[Cual] < Arma().Cargador && Balas[Cual] > 0)
	{
		Falta = Arma().Recarga;
		bRecarga = true;
		ULatinaSurSonido::Suena(this, TEXT("recarga"), GetOwner()->GetActorLocation(), .7f);
	}
}

void ULatinaSurArmas::TickComponent(float Delta, ELevelTick Tipo, FActorComponentTickFunction* Esta)
{
	Super::TickComponent(Delta, Tipo, Esta);
	if (!Cuerpo)
	{
		return;
	}
	Falta -= Delta;
	if (bRecarga && Falta <= 0)
	{
		const int32 N = FMath::Min(Arma().Cargador - EnCargador[Cual], Balas[Cual]);
		EnCargador[Cual] += N;
		Balas[Cual] -= N;
		bRecarga = false;
	}
	const bool bAlza = bApunta && Cual > 0 && !Cuerpo->bHiddenInGame;
	Cuerpo->Apunta = FMath::FInterpTo(Cuerpo->Apunta, bAlza ? (bRecarga ? .55f : 1.f) : 0.f, Delta, 14.f);
	Cuerpo->Retroceso = FMath::FInterpTo(Cuerpo->Retroceso, 0.f, Delta, 16.f);
	const bool bSeVe = Cuerpo->Apunta > .12f && Cual > 0;
	if (Hierro->IsVisible() != bSeVe)
	{
		Hierro->SetVisibility(bSeVe);
	}
	if (bSeVe)
	{
		Hierro->SetRelativeTransform(Cuerpo->Mano);
	}
	if (Luce > 0 && (Luce -= Delta) <= 0)
	{
		Fogonazo->SetVisibility(false);
	}
}

bool ULatinaSurArmas::Ataca(const FVector& Hacia, float Punteria)
{
	AActor* Yo = GetOwner();
	if (Falta > 0 || !Cuerpo || ALatinaSurPolicia::EnColegio(Yo->GetActorLocation()))
	{
		return false;
	}
	UWorld* Mundo = GetWorld();
	const APawn* Peon = Cast<APawn>(Yo);
	const bool bJugador = Peon && Peon->IsPlayerControlled();
	Falta = Arma().Cadencia;
	ALatinaSurGente* Gente = ALatinaSurGente::Del(Mundo);
	if (Cual == 0)
	{
		// Puñetazo
		static const TCHAR* Cuales[] = {TEXT("01"), TEXT("02"), TEXT("03")};
		UAnimSequenceBase* A = LoadObject<UAnimSequenceBase>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Personas/Anim/MM_Attack_%s_LS"), Cuales[Golpe++ % 3]), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (A && Cuerpo->GetAnimInstance())
		{
			Cuerpo->GetAnimInstance()->PlaySlotAnimationAsDynamicMontage(A, TEXT("DefaultSlot"), .08f, .18f, 1.35f);
		}
		const FVector Frente = Yo->GetActorForwardVector(), Pie = Yo->GetActorLocation() - FVector(0, 0, 90);
		TArray<FHitResult> Toca;
		FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurGolpe), false, Yo);
		Mundo->SweepMultiByObjectType(Toca, Yo->GetActorLocation() + Frente * 30, Yo->GetActorLocation() + Frente * Arma().Alcance, FQuat::Identity, FCollisionObjectQueryParams(ECC_Pawn), FCollisionShape::MakeSphere(38), Sin);
		for (const FHitResult& T : Toca)
		{
			if (T.GetActor() == Gente || !T.GetActor())
			{
				continue;
			}
			T.GetActor()->TakeDamage(Arma().Dano, FDamageEvent(), Peon ? Peon->GetController() : nullptr, Yo);
			ULatinaSurSonido::Suena(this, TEXT("golpe"), T.ImpactPoint, 1);
			++Aciertos;
			return true;
		}
		if (const UPrimitiveComponent* B = Gente ? Gente->AlAlcance(Pie, Frente, Arma().Alcance + 40) : nullptr)
		{
			const FVector Donde = B->GetComponentLocation();
			if (Gente->Hiere(B, Arma().Dano, Frente * 200))
			{
				++Aciertos;
				ULatinaSurSonido::Suena(this, TEXT("golpe"), Donde, 1);
				Gente->Asusta(Donde, 900);
				if (bJugador)
				{
					ALatinaSurPolicia::Avisa(Mundo, ELatinaSurFalta::Golpe, Donde);
				}
			}
		}
		return true;
	}
	if (EnCargador[Cual] <= 0)
	{
		Falta = 0;
		Recarga();
		return false;
	}
	--EnCargador[Cual];
	++Disparos;
	Cuerpo->Retroceso = 1;
	const FVector Boca = Hierro->GetComponentTransform().TransformPosition(Arma().Boca);
	const FVector D = FMath::VRandCone((Hacia - Boca).GetSafeNormal(), FMath::DegreesToRadians(Arma().Dispersa / FMath::Max(Punteria, .08f)));
	FHitResult Toca;
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurDisparo), true, Yo);
	const FCollisionObjectQueryParams Que(ECC_TO_BITFIELD(ECC_WorldStatic) | ECC_TO_BITFIELD(ECC_WorldDynamic) | ECC_TO_BITFIELD(ECC_Pawn) | ECC_TO_BITFIELD(ECC_Vehicle) | ECC_TO_BITFIELD(ECC_PhysicsBody));
	const FVector Desde = Yo->GetActorLocation() + FVector(0, 0, 50);
	const bool bDa = Mundo->LineTraceSingleByObjectType(Toca, Desde, Boca + D * Arma().Alcance, Que, Sin);
	const FVector Fin = bDa ? FVector(Toca.ImpactPoint) : Boca + D * Arma().Alcance;
	Fogonazo->SetVisibility(true);
	Luce = .045f;
	ULatinaSurSonido::Suena(this, Arma().bLarga ? TEXT("fusil") : TEXT("pistola"), Boca, 1);
	if (ALatinaSurEfectos* E = ALatinaSurEfectos::Del(Mundo))
	{
		E->Traza(Boca, Fin);
		if (bDa)
		{
			E->Impacto(Fin, Toca.ImpactNormal, Toca.GetActor() && Toca.GetActor()->IsA<ALatinaSurCoche>());
		}
	}
	if (Gente)
	{
		Gente->Asusta(Boca, 4500);
	}
	if (bJugador)
	{
		ALatinaSurPolicia::Avisa(Mundo, ELatinaSurFalta::Disparo, Boca);
	}
	if (bDa && Toca.GetActor())
	{
		if (Toca.GetActor() == Gente)
		{
			if (Gente->Hiere(Toca.GetComponent(), Arma().Dano, D * 350))
			{
				++Aciertos;
				if (bJugador)
				{
					ALatinaSurPolicia::Avisa(Mundo, ELatinaSurFalta::Herido, Fin);
				}
			}
		}
		else if (Toca.GetActor()->IsA<APawn>())
		{
			++Aciertos;
			Toca.GetActor()->TakeDamage(Arma().Dano, FPointDamageEvent(Arma().Dano, Toca, D, nullptr), Peon ? Peon->GetController() : nullptr, Yo);
		}
	}
	return true;
}
