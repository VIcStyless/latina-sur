#include "Mapa/LatinaSurInstancias.h"

#include "Components/SceneComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LatinaSurInstancias)

ALatinaSurInstancias::ALatinaSurInstancias()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
	RootComponent->SetMobility(EComponentMobility::Static);
}