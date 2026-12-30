#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurPolicia.generated.h"

class ALatinaSurAgente;
class ALatinaSurCoche;

/** Lo que puede hacer que alguien llame a la policía. */
enum class ELatinaSurFalta : uint8 { Choque, Robo, Golpe, Disparo, Atropello, Herido, Agente, Cuantas };

USTRUCT()
struct FLatinaSurPatrulla
{
	GENERATED_BODY()

	UPROPERTY() TObjectPtr<ALatinaSurCoche> Coche;
	TArray<FVector2D> Camino;
	int32 Va = 0, Dentro = 2;
	float Piensa = 0, Atascada = 0, Atras = 0, Lado = 1, Quieta = 0;
	bool bVe = false;
};

/**
 * La Policía Vecinal, que no existe. Va en coche por las calles reales, busca donde te vio por última vez y te detiene si te alcanza.
 * Cinco niveles de aviso: hasta el segundo solo quiere pararte; desde el tercero, si has disparado, responde. En el colegio no entra nadie armado.
 */
UCLASS()
class LATINASUR_API ALatinaSurPolicia : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurPolicia();
	virtual void Tick(float Delta) override;

	static ALatinaSurPolicia* Del(const UWorld* Mundo);
	static void Avisa(UWorld* Mundo, ELatinaSurFalta Que, const FVector& Donde);

	/** El recinto del colegio y su acera: sin armas, sin daño y sin persecuciones. */
	static bool EnColegio(const FVector& Donde);

	int32 Nivel() const;
	void PonNivel(int32 Cual);
	/** Una patrulla con las luces puestas en ese sitio. Con velocidad, sale detrás de quien busquen; sin ella, se queda parada. */
	bool Pon(const FVector& Sitio, float Giro, float Velocidad);
	/** Lo mismo, pero esos centímetros por detrás del jugador, en su misma rodada. */
	bool PonDetras(double Cuanto, double Derecha, float Velocidad);
	void Olvida();

	/** De 0 a 1: lo que falta para que dejen de buscar, y para que te detengan. */
	float Escape() const;
	float Detencion() const { return Preso / 2.4f; }
	bool TeVen() const { return SinVer < .5f; }
	bool Dispara() const { return Nivel() >= 3; }

	void Agarra(float Delta) { Preso += Delta * 2; }
	FVector Ultimo = FVector::ZeroVector;
	float Cerco() const { return 7000.f + 4500.f * Nivel(); }
	const TArray<FLatinaSurPatrulla>& LasPatrullas() const { return Patrullas; }
	const TArray<TObjectPtr<ALatinaSurAgente>>& LosAgentes() const { return Agentes; }

private:
	void Manda(const FVector& Presa);
	/** Por dónde ha pasado el coche que huye: el sitio y el rumbo que llevaba esos centímetros atrás. */
	bool PorDetras(const APawn* Presa, double Cuanto, FVector& Sitio, FVector2D& Hacia) const;
	void Conduce(FLatinaSurPatrulla& P, const APawn* Presa, float Delta);
	bool Ve(const AActor* Desde, const FVector& Ojos, const APawn* Presa, float Max) const;

	UPROPERTY() TArray<FLatinaSurPatrulla> Patrullas;
	UPROPERTY() TArray<TObjectPtr<ALatinaSurAgente>> Agentes;
	TArray<FVector> Rastro;                      // las rodadas del coche que huye, una cada dos metros; la última es la más nueva
	float Calor = 0, SinVer = 99, Preso = 0, Siguiente = 0;
	bool bGrave = false;                         // algo más que roces de coche: detienen, no multan
	double Ultima[int32(ELatinaSurFalta::Cuantas)] = {};
};
