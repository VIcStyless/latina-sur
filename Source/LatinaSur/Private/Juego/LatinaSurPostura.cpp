#include "Juego/LatinaSurPostura.h"

#include "Components/PoseableMeshComponent.h"
#include "Engine/SkinnedAsset.h"
#include "ReferenceSkeleton.h"

bool FLatinaSurPostura::Empieza(UPoseableMeshComponent* Cuerpo)
{
	Malla = Cuerpo;
	const USkinnedAsset* Activo = Cuerpo ? Cuerpo->GetSkinnedAsset() : nullptr;
	if (!Activo)
	{
		return false;
	}
	const FReferenceSkeleton& Huesos = Activo->GetRefSkeleton();
	Reposo = Huesos.GetRefBonePose();
	Padre.SetNum(Reposo.Num());
	Indices.Reset();
	for (int32 i = 0; i < Reposo.Num(); ++i)
	{
		Padre[i] = Huesos.GetParentIndex(i);
		Indices.Add(Huesos.GetBoneName(i), i);
	}
	AReposo();
	return Reposo.Num() > 0;
}

void FLatinaSurPostura::AReposo()
{
	Local = Reposo;
	Componente.SetNum(Local.Num());
	Calcula(0);
}

void FLatinaSurPostura::Calcula(int32 Desde)
{
	for (int32 i = Desde; i < Local.Num(); ++i)
	{
		Componente[i] = Padre[i] < 0 ? Local[i] : Local[i] * Componente[Padre[i]];
	}
}

void FLatinaSurPostura::Aplica()
{
	UPoseableMeshComponent* Cuerpo = Malla.Get();
	if (Cuerpo && Cuerpo->BoneSpaceTransforms.Num() == Local.Num())
	{
		Cuerpo->BoneSpaceTransforms = Local;
		Cuerpo->MarkRefreshTransformDirty();
	}
}

int32 FLatinaSurPostura::Hueso(FName Nombre) const
{
	const int32* I = Indices.Find(Nombre);
	return I ? *I : INDEX_NONE;
}

FVector FLatinaSurPostura::Donde(FName Nombre) const
{
	const int32 I = Hueso(Nombre);
	return I == INDEX_NONE ? FVector::ZeroVector : Componente[I].GetLocation();
}

void FLatinaSurPostura::Pon(int32 Indice, const FTransform& EnComponente)
{
	Local[Indice] = Padre[Indice] < 0 ? EnComponente : EnComponente.GetRelativeTransform(Componente[Padre[Indice]]);
	Calcula(Indice);
}

void FLatinaSurPostura::Lleva(FName Nombre, const FVector& Sitio)
{
	const int32 I = Hueso(Nombre);
	if (I != INDEX_NONE)
	{
		FTransform T = Componente[I];
		T.SetLocation(Sitio);
		Pon(I, T);
	}
}

void FLatinaSurPostura::Gira(FName Nombre, const FQuat& Giro)
{
	const int32 I = Hueso(Nombre);
	if (I != INDEX_NONE)
	{
		FTransform T = Componente[I];
		T.SetRotation((Giro * T.GetRotation()).GetNormalized());
		Pon(I, T);
	}
}

void FLatinaSurPostura::Dobla(FName Raiz, FName Medio, FName Extremo, const FVector& Meta, const FVector& Polo)
{
	const int32 A = Hueso(Raiz), B = Hueso(Medio), C = Hueso(Extremo);
	if (A == INDEX_NONE || B == INDEX_NONE || C == INDEX_NONE)
	{
		return;
	}
	const FVector PA = Componente[A].GetLocation(), PB = Componente[B].GetLocation(), PC = Componente[C].GetLocation();
	const double L1 = (PB - PA).Size(), L2 = (PC - PB).Size();
	FVector Hacia = Meta - PA;
	const double D = FMath::Clamp(Hacia.Size(), FMath::Abs(L1 - L2) + .5, (L1 + L2) * .998);
	Hacia = Hacia.GetSafeNormal();
	const double Coseno = FMath::Clamp((L1 * L1 + D * D - L2 * L2) / (2 * L1 * D), -1.0, 1.0);
	const FVector Fuera = FVector::VectorPlaneProject(Polo, Hacia).GetSafeNormal();
	const FVector NuevoB = PA + Hacia * (L1 * Coseno) + Fuera * (L1 * FMath::Sqrt(1 - Coseno * Coseno));
	const FVector NuevoC = PA + Hacia * D;
	Gira(Raiz, FQuat::FindBetweenVectors(PB - PA, NuevoB - PA));
	const FVector B2 = Componente[B].GetLocation(), C2 = Componente[C].GetLocation();
	Gira(Medio, FQuat::FindBetweenVectors(C2 - B2, NuevoC - B2));
}

void FLatinaSurPostura::CierraManos(float Grados)
{
	static const TCHAR* Dedos[] = {TEXT("index"), TEXT("middle"), TEXT("ring"), TEXT("pinky")};
	for (const TCHAR* Lado : {TEXT("l"), TEXT("r")})
	{
		const FVector Mano = Donde(*FString::Printf(TEXT("hand_%s"), Lado));
		const FVector Nudillo = Donde(*FString::Printf(TEXT("middle_01_%s"), Lado));
		const FVector Pulgar = Donde(*FString::Printf(TEXT("thumb_01_%s"), Lado));
		const FVector Largo = (Nudillo - Mano).GetSafeNormal();
		// El eje de cierre va de un lado a otro de la palma
		const FVector Eje = FVector::VectorPlaneProject(Pulgar - Mano, Largo).GetSafeNormal() * (*Lado == 'l' ? 1.f : -1.f);
		for (const TCHAR* Dedo : Dedos)
		{
			for (int32 k = 1; k <= 3; ++k)
			{
				Gira(*FString::Printf(TEXT("%s_0%d_%s"), Dedo, k, Lado), FQuat(Eje, FMath::DegreesToRadians(Grados)));
			}
		}
	}
}
