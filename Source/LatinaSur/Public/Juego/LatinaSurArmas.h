#pragma once

#include "Components/ActorComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "LatinaSurArmas.generated.h"

class UPointLightComponent;
class UStaticMesh;
class UStaticMeshComponent;

/** Un arma. Nombres inventados; las mallas son las de las plantillas de Unreal. */
struct FLatinaSurArma
{
	const TCHAR* Nombre;
	const TCHAR* Malla;                  // vacía, a puñetazos
	float Dano, Cadencia, Alcance, Dispersa, Recarga;
	int32 Cargador;
	bool bAuto, bLarga;
	FVector Boca;                        // desde el origen de la malla
};

/** El cuerpo de quien lleva un arma: sobre la animación que toque, levanta los brazos y apunta. */
UCLASS()
class LATINASUR_API ULatinaSurCuerpo : public USkeletalMeshComponent
{
	GENERATED_BODY()

public:
	virtual void FinalizeBoneTransform() override;

	/** Hacia dónde mira el arma, en el mundo. */
	FRotator Mira = FRotator::ZeroRotator;
	float Apunta = 0;                    // de 0 a 1
	float Retroceso = 0;
	bool bLarga = false;

	/** Dónde queda la mano derecha y cómo va girada el arma, en el espacio del cuerpo. */
	FTransform Mano = FTransform::Identity;
};

/** Lo que lleva encima quien puede disparar: el jugador, la policía y los enemigos de las misiones. */
UCLASS()
class LATINASUR_API ULatinaSurArmas : public UActorComponent
{
	GENERATED_BODY()

public:
	ULatinaSurArmas();
	virtual void TickComponent(float Delta, ELevelTick Tipo, FActorComponentTickFunction* Esta) override;

	static const TArray<FLatinaSurArma>& Todas();

	void Empieza(ULatinaSurCuerpo* QueCuerpo);
	void Coge(int32 Cual, int32 Balas);
	void Saca(int32 Cual);
	void Siguiente(int32 Paso);
	void Recarga();

	/** Dispara o pega hacia un punto. Devuelve si ha salido algo. */
	bool Ataca(const FVector& Hacia, float Punteria = 1);

	const FLatinaSurArma& Arma() const { return Todas()[Cual]; }
	bool Tiene(int32 X) const { return X == 0 || Balas[X] + EnCargador[X] > 0 || bSuya[X]; }
	bool Recargando() const { return Falta > 0 && bRecarga; }

	int32 Cual = 0;
	bool bApunta = false;
	bool bSuya[3] = {true, false, false};
	int32 Balas[3] = {}, EnCargador[3] = {};
	int32 Disparos = 0, Aciertos = 0;

private:
	UPROPERTY() TObjectPtr<ULatinaSurCuerpo> Cuerpo;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Hierro;
	UPROPERTY() TObjectPtr<UPointLightComponent> Fogonazo;
	float Falta = 0, Luce = 0;
	bool bRecarga = false;
	int32 Golpe = 0;
};
