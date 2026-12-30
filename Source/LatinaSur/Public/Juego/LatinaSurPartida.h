#pragma once

#include "GameFramework/SaveGame.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "LatinaSurPartida.generated.h"

class ALatinaSurPersonaje;

/** Uno de los tres protagonistas: adultos, del barrio y completamente inventados. */
struct FLatinaSurProtagonista
{
	const TCHAR* Nombre;
	const TCHAR* Apodo;
	int32 Edad;
	const TCHAR* Oficio;
	const TCHAR* Malla;
	const TCHAR* Frase;
	FLinearColor Color;
	FVector Casa;                        // dónde empieza: los pies
	float Hacia;
	float Corre;                         // multiplica la velocidad
	float Aguante;
};

/** Lo que cada protagonista lleva encima y dónde está. */
USTRUCT()
struct FLatinaSurEstado
{
	GENERATED_BODY()

	UPROPERTY() FVector Donde = FVector::ZeroVector;
	UPROPERTY() float Hacia = 0;
	UPROPERTY() float Vida = 100;
	UPROPERTY() int32 Dinero = 40;
	UPROPERTY() TArray<int32> Balas;     // por arma: en el cargador y de reserva; -1, no la tiene
	UPROPERTY() TArray<int32> Cargador;
	UPROPERTY() bool bColocado = false;
};

UCLASS()
class LATINASUR_API ULatinaSurGuardado : public USaveGame
{
	GENERATED_BODY()

public:
	UPROPERTY() int32 Version = 1;
	UPROPERTY() int32 Quien = 0;
	UPROPERTY() TArray<FLatinaSurEstado> Estados;
	UPROPERTY() TArray<FName> Hechas;
	UPROPERTY() TMap<FName, float> Marcas;           // la mejor marca de cada actividad
	UPROPERTY() float Hora = 17;
	UPROPERTY() int32 Dia = 1;
	UPROPERTY() float Segundos = 0;
	UPROPERTY() TArray<int32> Azulejos;
	UPROPERTY() float Volumen = .8f;
	UPROPERTY() float Musica = .6f;
	UPROPERTY() float Raton = 1;
	UPROPERTY() int32 Calidad = 2;
	UPROPERTY() bool bAlReves = false;
};

/** La partida: quién se lleva, dinero, misiones hechas y ajustes. Se guarda sola al acabar una misión, al dormir y al salir. */
UCLASS()
class LATINASUR_API ULatinaSurPartida : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Otros) override;

	static ULatinaSurPartida* Dame(const UObject* Mundo);
	static const TArray<FLatinaSurProtagonista>& Protagonistas();

	const FLatinaSurProtagonista& Protagonista() const { return Protagonistas()[Datos->Quien]; }
	FLatinaSurEstado& Estado() { return Datos->Estados[Datos->Quien]; }

	/** El juego lo lleva un guion de prueba y no una persona. */
	static bool DePrueba();

	void Nueva();
	/** Antes de empezar de cero: la partida que haya se copia a otra ranura, por si acaso. */
	void Aparta();
	bool Guarda(const ALatinaSurPersonaje* Quien = nullptr);
	bool HayGuardada() const;

	/** Copia al estado lo que lleva el personaje, y al revés. */
	void Apunta(const ALatinaSurPersonaje* Quien);
	void Viste(ALatinaSurPersonaje* Quien);

	void Paga(int32 Cuanto);
	bool Cobra(int32 Cuanto);
	bool Hecha(FName Mision) const { return Datos->Hechas.Contains(Mision); }

	void AplicaAjustes(UObject* Mundo);

	UPROPERTY() TObjectPtr<ULatinaSurGuardado> Datos;

	/** El último ingreso o gasto, para enseñarlo un momento. */
	int32 Cambio = 0;
	double Cambiado = -99;

private:
	/** Las pruebas guardan aparte, para no tocar la partida de quien juega. */
	static const TCHAR* Ranura() { return DePrueba() ? TEXT("LatinaSur_pruebas") : TEXT("LatinaSur"); }
};
