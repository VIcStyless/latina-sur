#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurTrafico.generated.h"

class ALatinaSurCoche;
class ULatinaSurRed;
class UInstancedStaticMeshComponent;

/** Un vehículo que va por su carril. */
USTRUCT()
struct FLatinaSurMovil
{
	GENERATED_BODY()

	UPROPERTY() TObjectPtr<ALatinaSurCoche> Coche;
	TArray<int32> Ruta;                  // carriles: los que acaba de dejar, el suyo y los siguientes
	int32 Va = 0;
	float S = 0, V = 0, Crucero = 1, Parado = 0, Paciencia = 8, Frena = 0;
	FVector Frente = FVector::ForwardVector;
	bool bSinSalida = false;
};

/** Un coche al alcance del jugador: del tráfico, suelto o aparcado. */
struct FLatinaSurHallado
{
	ALatinaSurCoche* Coche = nullptr;
	UInstancedStaticMeshComponent* Fila = nullptr;
	int32 Cual = INDEX_NONE;
	FString Modelo;

	explicit operator bool() const { return Coche || Fila; }
};

/**
 * El tráfico alrededor del jugador. Cada coche mantiene la distancia con el de delante, para en los semáforos, cede el paso en los cruces y
 * espera a quien cruza. La red la calcula Herramientas/mapa/trafico.py. También enciende los semáforos y despierta a los coches aparcados.
 */
UCLASS()
class LATINASUR_API ALatinaSurTrafico : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurTrafico();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;

	static ALatinaSurTrafico* Del(const UWorld* Mundo);

	/** El coche deja de ir por su carril: ahora lo lleva alguien o lo mueve la física. */
	void Olvida(ALatinaSurCoche* Cual);

	/** Un coche aparcado pasa a ser un vehículo de verdad. */
	ALatinaSurCoche* Despierta(UInstancedStaticMeshComponent* Fila, int32 Cual, const FVector& Velocidad = FVector::ZeroVector);

	/** El que se puede coger desde ahí. */
	FLatinaSurHallado Busca(const FVector& Donde, float Max = 150) const;

	/** Para que no lo borre mientras haga falta (misiones, policía) y para que lo borre cuando ya no. */
	void Cuida(ALatinaSurCoche* Cual);

	/** Cuántos circulan, cuántos llevan más de medio minuto parados y cuántos ha habido que quitar por atasco. */
	int32 EnMarcha() const { return Moviles.Num(); }
	int32 Atascados() const;
	int32 Retirados = 0;

	/** Kilómetros recorridos entre todos y choques entre ellos, para las pruebas. */
	double Kilometros = 0;
	int32 Roces = 0;

private:
	struct FBulto { FVector2D P, V; float R, Z; const AActor* De; bool bDeFrente; };
	struct FPide { int32 Movil; float Llega; int32 Orden; FVector2D Frente; bool bDentro; };

	FVector Punto(const FLatinaSurMovil& M, float D, FVector* Frente = nullptr) const;
	void Alarga(FLatinaSurMovil& M) const;
	void Junta(const FVector& Ojo);
	float Hasta(const FLatinaSurMovil& M, float Mira, float& SuVelocidad) const;
	bool Cede(int32 Cual, int32 Enlace, int32 De, float Llega) const;
	void Mueve(int32 Cual, float Delta);
	bool Aparece(const FVector& Ojo, const FVector& Mira, bool bAlEmpezar);
	void MiraSemaforos(const FVector& Ojo);

	UPROPERTY() TArray<FLatinaSurMovil> Moviles;
	UPROPERTY() TArray<TObjectPtr<ALatinaSurCoche>> Sueltos;
	UPROPERTY() TArray<TObjectPtr<UInstancedStaticMeshComponent>> Lamparas;

	const ULatinaSurRed* Red = nullptr;
	TArray<FBulto> Bultos;
	TMultiMap<int32, FPide> Pedidos;                 // por enlace: quién está dentro o a punto de entrar
	TArray<bool> Muere;                              // carriles que acaban en un fondo de saco
	TArray<int32> Cerca;
	FVector UltimoOjo = FVector(1e9);
	float MiraLuces = 0;
	uint32 Pintado = 0;
	bool bEmpezado = false;
};
