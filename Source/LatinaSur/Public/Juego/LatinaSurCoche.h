#pragma once

#include "GameFramework/Pawn.h"
#include "LatinaSurCoche.generated.h"

class ACharacter;
class UBoxComponent;
class UCameraComponent;
class UInstancedStaticMeshComponent;
class UPhysicalMaterial;
class USpotLightComponent;
class USpringArmComponent;
class UStaticMeshComponent;

/** Un modelo de vehículo. Las medidas salen de coches.csv; el comportamiento, de LatinaSurCoche.cpp. */
struct FLatinaSurFicha
{
	FString Nombre, Rotulo;
	float Largo = 450, Ancho = 180, EjeDel = 130, EjeTras = -135, Via = 78, Rueda = 32, Alto = 145;
	float Masa = 1200, Potencia = 75, Tope = 170, Agarre = 1, Dureza = 1.7f;
	int32 Tira = 0;                      // 0 delante, 1 detrás, 2 las cuatro
	bool bColor = true;                  // lleva la carta de colores
};

/**
 * Vehículo que se puede conducir. En el tráfico lo mueve ALatinaSurTrafico por su carril; en cuanto alguien se sube o choca con él pasa a la
 * física de Chaos: una caja con peso sobre cuatro ruedas que buscan el suelo, con muelle, amortiguador y agarre.
 */
UCLASS()
class LATINASUR_API ALatinaSurCoche : public APawn
{
	GENERATED_BODY()

public:
	ALatinaSurCoche();
	virtual void Tick(float Delta) override;
	virtual void SetupPlayerInputComponent(UInputComponent* Entrada) override;
	virtual void PawnClientRestart() override;
	virtual float TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con) override;

	static const TArray<FLatinaSurFicha>& Fichas();
	static int32 Cual(const FString& Nombre);

	/** Pone un vehículo en el suelo. Suelto, con su física; si no, para el tráfico. */
	static ALatinaSurCoche* Crea(UWorld* Mundo, int32 Modelo, const FVector& Suelo, float Hacia, bool bSuelto, float Tono = .5f, float Color = 1);

	const FLatinaSurFicha& Ficha() const { return Fichas()[Modelo]; }
	bool EstaSuelto() const { return bSuelto; }
	void Suelta(const FVector& Velocidad = FVector::ZeroVector);

	/** Para el tráfico: lo pone en su sitio y gira las ruedas. */
	void Lleva(const FVector& Suelo, const FQuat& Giro, float Velocidad, float Volante, float Delta);

	bool Monta(ACharacter* Quien);
	bool Baja(bool bALaFuerza = false);
	ACharacter* Conductor() const { return Dentro; }

	/** Punto del suelo bajo su centro, y velocidad con signo a lo largo, en cm/s. */
	FVector Suelo() const;
	/** Le da una velocidad de golpe, sin que gire. */
	void Impulsa(const FVector& Velocidad);
	float Marcha() const;
	float KmH() const { return FMath::Abs(Marcha()) * .036f; }

	/** Mandos, de -1 a 1. Los usan el jugador, la policía y las pruebas. */
	float Acelera = 0, Volante = 0;
	bool bFrenoMano = false;

	void Dana(float Cuanto, AActor* DeQuien = nullptr);
	float Vida = 1000;
	bool bRoto = false;
	bool bLuces = false;                         // aparcado con las luces dadas
	bool bSirena = false;
	bool bFrenando = false;
	bool bConDuenno = false;             // alguien lo conducía cuando se lo quitaron
	float Motor = 0;                     // de 0 a 1, para el sonido
	float Derrapa = 0;
	int32 Golpes = 0;
	double Metros = 0;
	int32 Modelo = 0;
	float ColorTono = .5f, ColorCual = 1;

	/** La radio: la siguiente emisora, o ninguna. */
	void Radio(int32 Cual = -2);
	FString EmisoraTexto;
	float EmisoraVista = 0;
	float Bocanada = 0;

	/** Lo borra quien lleva la cuenta cuando nadie lo ve. */
	double Abandonado = 0;

private:
	void Viste();
	void Rueda(float H);
	bool Tick_Quieto(const FVector& V) const;
	void Luces();
	void Ruido(float Delta);

	UFUNCTION() void AlChocar(UPrimitiveComponent* Mio, AActor* Otro, UPrimitiveComponent* Suyo, FVector Impulso, const FHitResult& Toca);

	UPROPERTY() TObjectPtr<UBoxComponent> Caja;
	UPROPERTY() TObjectPtr<USceneComponent> Carga;
	UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> Cuerpo;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Ruedas;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Frenos;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Faros;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Destellos;
	UPROPERTY() TObjectPtr<USpotLightComponent> Foco;
	UPROPERTY() TObjectPtr<USpringArmComponent> Brazo;
	UPROPERTY() TObjectPtr<UCameraComponent> Camara;
	UPROPERTY() TObjectPtr<UPhysicalMaterial> Resbala;
	UPROPERTY() TObjectPtr<ACharacter> Dentro;
	UPROPERTY() TObjectPtr<class UAudioComponent> SuenaMotor;
	UPROPERTY() TObjectPtr<class UAudioComponent> SuenaRueda;
	UPROPERTY() TObjectPtr<class UAudioComponent> SuenaSirena;
	UPROPERTY() TObjectPtr<class UAudioComponent> SuenaRadio;

	float Centro = 70;                   // altura del centro de la caja sobre el suelo
	float Gira = 0;                      // grados de las ruedas de delante
	float Sube[4] = {}, Vueltas[4] = {};
	bool bApoya[4] = {};
	bool bSuelto = false;
	float SinMirar = 9, Volcado = 0, UltimoGolpe = 0;
	FVector Antes = FVector::ZeroVector;
};
