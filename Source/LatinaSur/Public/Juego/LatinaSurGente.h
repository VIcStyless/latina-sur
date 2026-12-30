#pragma once

#include "GameFramework/Actor.h"
#include "Juego/LatinaSurPostura.h"
#include "LatinaSurGente.generated.h"

class UAnimSequenceBase;
class UBlendSpace;
class UCapsuleComponent;
class UMaterialInterface;
class UPoseableMeshComponent;
class USkeletalMesh;
class USkeletalMeshComponent;

/** Lo que está haciendo un vecino. */
enum class ELatinaSurHace : uint8 { Nada, Anda, Corre, Espera, Charla, Sentado, Huye, Caido };

/** Un vecino en escena. Los que se alejan se recolocan en otro sitio, con otro cuerpo y otra ropa. */
USTRUCT()
struct FLatinaSurVecino
{
	GENERATED_BODY()

	UPROPERTY() TObjectPtr<UCapsuleComponent> Bulto;
	UPROPERTY() TObjectPtr<USkeletalMeshComponent> Cuerpo;

	/** Solo para quien está sentado: una postura fija. */
	UPROPERTY() TObjectPtr<UPoseableMeshComponent> Quieto;

	ELatinaSurHace Hace = ELatinaSurHace::Nada;
	int32 Quien = 0;
	int32 Desde = INDEX_NONE, Hacia = INDEX_NONE, Banco = INDEX_NONE;
	FVector Sitio = FVector::ZeroVector, Meta = FVector::ZeroVector;
	float Rumbo = 0, Ritmo = 130, Velocidad = 0, Lado = 0, Espera = 0, Suelo = 0, MiraSuelo = 0, Parado = 0, Alto = 170, Avance = 0;
	bool bCruza = false;
	float Vida = 100, Susto = 0;
	FVector Miedo = FVector::ZeroVector;
};

/**
 * Los vecinos que andan por las aceras, los caminos y los pasos de peatones, siempre alrededor del jugador.
 * La red la calcula Herramientas/mapa/peatones.py. Todos son adultos ficticios (Herramientas/blender/personas.py).
 */
UCLASS()
class LATINASUR_API ALatinaSurGente : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurGente();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;

	/** Cuántos hay ahora en escena haciendo algo, y cuántos se han quedado trabados desde que empezó la partida. */
	int32 EnEscena() const;
	int32 Trabados = 0;

	/** Un cuerpo de vecino al azar, con su ropa, para quien vaya en bici. */
	USkeletalMesh* UnCuerpo(int32 Cual, bool bEnBici = false) const;

	static ALatinaSurGente* Del(const UWorld* Mundo);

	/** Quien está cruzando o corriendo por la calzada, para que los coches paren. */
	void EnLaCalzada(TFunctionRef<void(const FVector&, const FVector&)> Para) const;

	/** Un ruido o una pelea: quien lo tiene cerca echa a correr. Devuelve cuántos lo han visto. */
	int32 Asusta(const FVector& Donde, float Radio);

	/** El golpe o el disparo que da en un vecino. */
	bool Hiere(const UPrimitiveComponent* Bulto, float Cuanto, const FVector& Empuje);

	/** Quien está al alcance de un puñetazo. */
	const UPrimitiveComponent* AlAlcance(const FVector& Donde, const FVector& Hacia, float Largo) const;

	/** Saca a alguien de un coche: aparece a su lado y se va corriendo. */
	void Echa(const FVector& Donde, float Hacia);

	/** Cuántos hay a menos de esa distancia. */
	int32 Testigos(const FVector& Donde, float Radio) const;

private:
	struct FPunto { FVector3f P; float Hueco; float Vida; };

	/** Alguien con sitio propio: quien atiende un puesto, quien lee en la biblioteca. */
	struct FFijo { FVector4f Sitio; bool bSentado; int32 Quien; int32 Ropa; };

	bool LeeRed();
	void MiraCerca(const FVector& Ojo);
	void Coloca(FLatinaSurVecino& V, bool bAlEmpezar, const FVector& Ojo, const FVector& Mira);
	bool Viste(FLatinaSurVecino& V, int32 Quien, int32 Ropa);
	void Crea(FLatinaSurVecino& V);
	void Sienta(FLatinaSurVecino& V, const FVector4f& Asiento, float Corre, int32 Quien, int32 Ropa);
	void MiraFijos(const FVector& Ojo);
	void Quita(FLatinaSurVecino& V);
	void Mueve(FLatinaSurVecino& V, float Delta);
	void Escapa(FLatinaSurVecino& V, float Delta);
	void Cae(FLatinaSurVecino& V, const FVector& Empuje);
	void MiraCoches();
	int32 Sigue(FLatinaSurVecino& V) const;
	FVector EnCamino(const FLatinaSurVecino& V, float Avance) const;
	bool Cruce(int32 A, int32 B) const;
	float AlturaSuelo(const FVector& Donde, float SiNo) const;

	UPROPERTY() TArray<FLatinaSurVecino> Vecinos;
	UPROPERTY() TArray<FLatinaSurVecino> Fijos;                  // uno por cada sitio de Puestos
	TArray<FFijo> Puestos;
	float MiraFijosEn = 0;
	UPROPERTY() TArray<TObjectPtr<USkeletalMesh>> Cuerpos;
	UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> Ropas;    // la segunda ropa de cada cuerpo, seguida
	TArray<int32> RopaDesde;
	UPROPERTY() TObjectPtr<UBlendSpace> Andares;
	UPROPERTY() TArray<TObjectPtr<UAnimSequenceBase>> Caidas;

	TArray<FPunto> Puntos;
	TArray<int32> Inicio, Vecindad;                              // vecinos de cada punto, seguidos; en negativo, por un paso de peatones
	TArray<FVector4f> Bancos;
	TMap<FIntPoint, TArray<int32>> Casillas, CasillasBanco;
	TArray<int32> Cerca, BancosCerca;
	FVector UltimoOjo = FVector(1e9);
	int32 Quiero = 0, Turno = 0;
	bool bEmpezado = false;
};
