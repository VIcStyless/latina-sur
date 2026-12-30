#pragma once

#include "GameFramework/Pawn.h"
#include "LatinaSurAvion.generated.h"

class ACharacter;
class UBoxComponent;
class UCameraComponent;
class USpringArmComponent;
class UStaticMeshComponent;

/** Una avioneta del aeródromo. Las tres son inventadas; medidas en cm y cm/s. */
struct FLatinaSurAvioneta
{
	const TCHAR* Nombre;
	const TCHAR* Rotulo;
	float Largo, Ancho, Morro;           // de punta a punta, y dónde está la hélice por delante del centro
	float Eje;                           // altura de la hélice sobre el centro
	float Pata, Via, Rueda;              // del centro al suelo, media distancia entre ruedas y dónde va la tercera (delante, si es positiva)
	float Empuje, Crucero, Perdida;      // aceleración a tope, velocidad máxima y la mínima a la que se sostiene
	float Alabeo, Cabeceo;               // grados por segundo
	float Reposo;                        // cabeceo parada en el suelo
};

/** Avioneta que se pilota: empuje, sustentación, pérdida, resistencia y tren de aterrizaje, con un vuelo hecho para jugar. */
UCLASS()
class LATINASUR_API ALatinaSurAvion : public APawn
{
	GENERATED_BODY()

public:
	ALatinaSurAvion();
	virtual void Tick(float Delta) override;
	virtual void SetupPlayerInputComponent(UInputComponent* Entrada) override;
	virtual void PawnClientRestart() override;
	virtual float TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con) override;

	static const TArray<FLatinaSurAvioneta>& Fichas();
	static ALatinaSurAvion* Crea(UWorld* Mundo, int32 Modelo, const FVector& Suelo, float Hacia);

	const FLatinaSurAvioneta& Ficha() const { return Fichas()[Modelo]; }
	bool Monta(ACharacter* Quien);
	/** En tierra se baja; en el aire salta con paracaídas. */
	bool Baja(bool bALaFuerza = false);
	bool EstaLibre() const { return !Dentro && Ronda.IsEmpty() && !bRoto; }

	/** Vuela sola por esos puntos, en redondo. */
	void Pasea(const TArray<FVector>& Puntos, float Velocidad);

	float KmH() const { return V.Size() * .036f; }
	float Altura() const { return SobreSuelo * .01f; }
	bool EnTierra() const { return bApoya; }
	bool EnPerdida() const { return bPierde; }

	FVector V = FVector::ZeroVector;
	float Gas = 0;                       // de 0 a 1
	FVector2D Palanca = FVector2D::ZeroVector;   // x, alabeo a la derecha; y, morro arriba
	float Sube = 0;                      // lo que piden W y S al gas
	bool bFrena = false, bDirecto = false;
	float Vida = 100;
	bool bRoto = false;
	double Metros = 0;
	int32 Despegues = 0, Aterrizajes = 0;
	int32 Modelo = 0;

private:
	void Viste();
	void Vuela(float Delta);
	void Rueda(float Delta);
	void Estrella(const FVector& Donde);

	UPROPERTY() TObjectPtr<UBoxComponent> Caja;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Cuerpo;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Helice;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Disco;
	UPROPERTY() TObjectPtr<USpringArmComponent> Brazo;
	UPROPERTY() TObjectPtr<UCameraComponent> Camara;
	UPROPERTY() TObjectPtr<ACharacter> Dentro;
	UPROPERTY() TObjectPtr<class UAudioComponent> Ruido;

	TArray<FVector> Ronda;
	float EnRonda = 0, VRonda = 4000;
	float SobreSuelo = 0, Gira = 0, SinRaton = 9, EnAire = 0;
	bool bApoya = true, bPierde = false, bVuela = false;
	FVector2D Tiembla = FVector2D::ZeroVector;
};
