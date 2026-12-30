#pragma once

#include "GameFramework/Pawn.h"
#include "Juego/LatinaSurPostura.h"
#include "LatinaSurBici.generated.h"

class ACharacter;
class UAudioComponent;
class UBoxComponent;
class UCameraComponent;
class UPoseableMeshComponent;
class USkeletalMesh;
class USpotLightComponent;
class USpringArmComponent;
class UStaticMeshComponent;

/** Medidas (cm) y empuje de un vehículo de dos ruedas. El origen del cuadro está en el suelo, a medio camino entre las ruedas. */
struct FLatinaSurDosRuedas
{
	bool bMotor = false;
	const TCHAR* Rotulo = TEXT("Montar en la bici");
	float Radio = 33, Base = 106;                                      // la rueda, y lo que hay de eje a eje
	float Aguanta = 24;                                                // lo que ceden brazos y piernas, o la suspensión
	float Tope = 1700, Fuerza = 4.2e4f, FuerzaMas = 9.5e4f, Tiron = 240, TironMas = 380, Frena = 680;
	float Lanza = 18;                                                  // grados que se echa atrás el eje de la dirección
	FVector Pedalier = FVector(-9, 0, 31), Sillin = FVector(-30, 0, 80), Direccion = FVector(33, 0, 72);
	FVector Puno = FVector(5, 30, 31);                                 // agarre derecho, desde la dirección
	float AnchoPedal = 13.5f;
};

/**
 * Bici que se puede montar. No usa Chaos: cada rueda busca el suelo y el ciclista es un peso sobre un muelle (sus brazos y piernas).
 * Así las ruedas siguen los badenes del pumptrack, el cuerpo los absorbe y la bici despega si el suelo cae más deprisa que él.
 *
 * Pedalear W, frenar S, girar A y D, esprintar Mayús, saltar Espacio, montar y bajar E. Con mando: palanca, L3, A e Y.
 */
UCLASS()
class LATINASUR_API ALatinaSurBici : public APawn
{
	GENERATED_BODY()

public:
	ALatinaSurBici();

	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;
	virtual void SetupPlayerInputComponent(UInputComponent* Entrada) override;
	virtual void PawnClientRestart() override;

	/** El personaje se sube y su jugador pasa a llevar la bici. */
	bool Monta(ACharacter* Quien);

	/** Se baja por el lado que esté libre. Con la bici en marcha, primero frena; con bYa, se baja como sea. */
	void Baja(bool bYa = false);

	/** Va sola, dando vueltas a una línea, con un vecino encima o con el jugador que ya la lleva. Sin línea, la suelta. Velocidad en cm/s. Con bIda, para al llegar al final. */
	void Pilota(const TArray<FVector>& Linea, float VelocidadCrucero, USkeletalMesh* Vecino, bool bIda = false);

	/** Deja la bici en el suelo, derecha y parada. */
	void Planta(const FVector& Donde, float Hacia);

	/** Las medidas de esta. La moto trae las suyas. */
	virtual const FLatinaSurDosRuedas& Ficha() const;

	bool EstaLibre() const { return !Dentro && Ruta.IsEmpty(); }
	bool EnElAire() const { return bAire; }
	float KmH() const { return FMath::Abs(Velocidad) * .036f; }

	/** Segundos del último vuelo, o del que está en marcha. */
	float Vuelo() const { return EnVuelo; }

	/** Metros recorridos, vuelos de más de 0,15 s y golpes desde que se montó. Lo usan las pruebas. */
	double Metros = 0;
	int32 Vuelos = 0;
	int32 Golpes = 0;

	/** Para las pruebas y para quien la lleve sin mando: x gira y y pedalea o frena, de -1 a 1. */
	FVector2D Quiere = FVector2D::ZeroVector;
	bool bEsprinta = false;
	void Salta();

protected:
	/** Mallas y sitio de cada pieza. */
	virtual void Viste();
	void Malla(UStaticMeshComponent* Pieza, const TCHAR* Nombre) const;

private:
	void Avanza(float H);
	void Sale(const FVector& Contra, float Golpe);
	void Motor(float Delta);
	void PonCasco();
	bool AlturaRueda(const FVector& Donde, float& Z) const;
	void SigueRuta();
	void Coloca(float Delta);
	void PosaCiclista(float Delta);

protected:
	UPROPERTY() TObjectPtr<UBoxComponent> Bulto;
	UPROPERTY() TObjectPtr<USceneComponent> Balanceo;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Cuadro;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Manillar;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> RuedaDel;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> RuedaTras;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Biela;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Pedales;
	UPROPERTY() TObjectPtr<UPoseableMeshComponent> Ciclista;
	UPROPERTY() TObjectPtr<USpringArmComponent> Brazo;
	UPROPERTY() TObjectPtr<UCameraComponent> Camara;
	UPROPERTY() TObjectPtr<USpotLightComponent> Foco;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Piloto;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Casco;
	UPROPERTY() TObjectPtr<UAudioComponent> Suena;

private:
	/** El personaje que va encima, escondido mientras pedalea. */
	UPROPERTY() TObjectPtr<ACharacter> Dentro;

	FLatinaSurPostura Postura;
	TArray<FVector> Ruta;
	float Crucero = 0;
	int32 Tramo = 0;
	bool bSoloIda = false;

	FVector Sitio = FVector::ZeroVector;     // donde pisa, a medio camino entre las ruedas
	FVector UltimoBueno = FVector::ZeroVector;
	float Rumbo = 0;                         // grados
	float Velocidad = 0;                     // cm/s, a lo largo del suelo
	float Giro = 0;                          // grados de manillar
	float Cabeceo = 0;                       // radianes
	float Inclina = 0;                       // grados
	float Cuerpo = 0, SubeCuerpo = 0;        // altura del peso del ciclista y su velocidad
	float SubeSuelo = 0;
	float RuedaGiro = 0, BielaGiro = 0;      // radianes
	float EnVuelo = 0, Quieto = 0, SinMirar = 9, Atascada = 0, Vueltas = 0;
	float SaleGolpe = 0;                     // si se ha estampado, el golpe con el que sale despedido
	FVector SaleHacia = FVector::ZeroVector;
	bool bAire = false;
	bool bPosada = false;
	float Resto = 0;
};

/**
 * Moto trail de un cilindro, sobre la misma física que la bici pero con motor: hasta unos 125 km/h, con casco, luces y caídas de verdad.
 * Gas W, freno y marcha atrás S, girar A y D, apurar Mayús, montar y bajar E. La dibuja Herramientas/mapa/modelos_moto.py.
 */
UCLASS()
class LATINASUR_API ALatinaSurMoto : public ALatinaSurBici
{
	GENERATED_BODY()

public:
	virtual const FLatinaSurDosRuedas& Ficha() const override;

protected:
	virtual void Viste() override;
};
