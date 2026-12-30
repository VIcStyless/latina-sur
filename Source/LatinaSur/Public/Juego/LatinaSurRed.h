#pragma once

#include "Subsystems/WorldSubsystem.h"
#include "LatinaSurRed.generated.h"

/** Un carril, o un enlace dentro de un cruce. Lo escribe Herramientas/mapa/trafico.py. */
struct FLatinaSurCarril
{
	int32 Punto, Puntos;
	float Largo, Velocidad;              // cm y cm/s
	int32 Sigue, Siguen;                 // en Enlaces
	int32 Choque, Choques;               // en Choques
	int32 Cruce, Grupo, Tipo, Rango;

	bool EsEnlace() const { return (Tipo & 1) != 0; }
	bool EsServicio() const { return (Tipo & 2) != 0; }
};

enum class ELatinaSurLuz : uint8 { Verde, Ambar, Rojo };

/** La red de carriles del barrio: por ella van el tráfico, la policía y el GPS. */
UCLASS()
class LATINASUR_API ULatinaSurRed : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	struct FCruce { FVector3f Centro; float Eje, Desfase, Fases; };
	struct FLuz { FVector3f Donde; float Giro, Peatones, Cruce, Grupo; };

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& Mundo) override;

	bool Hay() const { return Carriles.Num() > 0; }

	/** Punto y dirección a cierta distancia del principio del carril. */
	FVector En(int32 Carril, float S, FVector* Frente = nullptr) const;

	/** El carril más cercano. Con dirección, el que vaya hacia ahí. */
	int32 Cercano(const FVector& Donde, float Max, float* S = nullptr, const FVector* Hacia = nullptr, bool bServicio = true, bool bPrincipal = false) const;

	/** Carriles a menos de Radio; repite los que pasan por varias casillas. */
	void Alrededor(const FVector& Donde, float Radio, TArray<int32>& Salen) const;

	/** Lo que marca un semáforo a los coches. */
	ELatinaSurLuz Luz(int32 Cruce, int32 Grupo) const;

	/** Si un peatón puede cruzar por ahí: sin semáforo cerca, siempre. */
	bool PasaPeaton(const FVector& Donde, const FVector& Hacia) const;

	/** El camino más corto en coche, como carriles seguidos. Si una punta cae en una vía sin salida a la calle, va hasta la calle más cercana. */
	bool Camino(const FVector& Desde, const FVector* Rumbo, const FVector& Hasta, TArray<int32>& Salen, bool bDesdePatio = false) const;

	/** Ese mismo camino, en puntos para dibujarlo. */
	void Traza(const TArray<int32>& Camino, const FVector& Desde, const FVector& Hasta, TArray<FVector2D>& Salen) const;

	TArray<FLatinaSurCarril> Carriles;
	TArray<FVector3f> Puntos;
	TArray<float> Acumula;               // distancia de cada punto al principio de su carril
	TArray<uint8> Pega;                  // carriles que un coche evita: los que suben un talud (3) y las medias vueltas en cinco metros (1)
	TArray<int32> Enlaces, Choques;
	TArray<FCruce> Cruces;
	TArray<FLuz> Luces;

	/** Nombre de la calle más cercana, si está a menos de Max. */
	FString Calle(const FVector& Donde, float Max = 3000) const;

	struct FTramoCalle { int32 Calle; FVector2D A, B; };
	TArray<FString> NombresCalle;
	TArray<FTramoCalle> TramosCalle;

private:
	static constexpr float Lado = 4000;
	static FIntPoint Casilla(double X, double Y) { return FIntPoint(FMath::FloorToInt32(X / Lado), FMath::FloorToInt32(Y / Lado)); }
	double Reloj() const;

	TMap<FIntPoint, TArray<int32>> PorCasilla;      // puntos
	TArray<int32> DePunto;                          // carril de cada punto
	TArray<uint8> Principal;                        // carriles desde los que se llega a todo el barrio y se vuelve
	void MarcaPrincipal();
	bool Une(int32 A, float SA, int32 B, float SB, TArray<int32>& Salen, float* EnTotal = nullptr) const;
};
