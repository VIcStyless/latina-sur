#pragma once

#include "GameFramework/PlayerController.h"
#include "LatinaSurMando.generated.h"

class ACameraActor;
class UAudioComponent;
class ALatinaSurPersonaje;

enum class ELatinaSurPantalla : uint8 { Juego, Inicio, Pausa, Mapa, Ajustes, Controles, Protagonistas, Telefono, Tienda, Misiones, Creditos };

/** Una línea de un menú. */
struct FLatinaSurOpcion
{
	FString Texto, Valor, Detalle;
	TFunction<void()> Elige;             // Intro, clic o el botón de abajo del mando
	TFunction<void(int32)> Cambia;       // izquierda o derecha
	bool bApagada = false;
	FBox2D Caja = FBox2D(ForceInit);     // dónde la ha pintado la interfaz, para el ratón
};

/** Lleva los menús, el mapa, el cambio de protagonista y lo que pasa cuando te detienen o te hieren. */
UCLASS()
class LATINASUR_API ALatinaSurMando : public APlayerController
{
	GENERATED_BODY()

public:
	ALatinaSurMando();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Motivo) override;
	virtual void PlayerTick(float Delta) override;
	virtual bool InputKey(const FInputKeyEventArgs& Que) override;

	/** El cuerpo del protagonista, vaya a pie o dentro de algo. */
	ALatinaSurPersonaje* Persona() const;

	void Abre(ELatinaSurPantalla Cual);
	void Vuelve();
	void Empieza();
	bool EnMenu() const { return Pantalla != ELatinaSurPantalla::Juego; }

	bool Encarna(int32 Quien);
	void Detenido();
	/** Por conducir mal: se paga y se sigue. */
	void Multado();
	void Herido();

	/** A quien sea, donde sea, con un fundido. */
	void Lleva(const FVector& Pies, float Hacia, const FString& Aviso = FString());

	void Avisa(const FString& Texto, float Segundos = 5);
	void Marca(const FVector& Donde);
	void QuitaMarca() { bMarca = false; Ruta.Reset(); }

	ELatinaSurPantalla Pantalla = ELatinaSurPantalla::Juego;
	TArray<FLatinaSurOpcion> Opciones;
	int32 Elegida = 0;
	FString Titulo;

	// El mapa: su centro en cm del juego y cuántos cm caben a lo alto
	FVector2D Centro = FVector2D::ZeroVector;
	double Alto = 180000;
	FVector2D Raton = FVector2D::ZeroVector;
	int32 Sitio = INDEX_NONE;

	// El camino marcado, por calles de verdad
	bool bMarca = false;
	FVector Meta = FVector::ZeroVector;
	TArray<FVector2D> Ruta;

	FString Aviso, Cartel, SubCartel;
	float QuedaAviso = 0, QuedaCartel = 0;
	float Barrido = 0;                   // de 1 a 0: la cortinilla al cambiar de protagonista
	FLinearColor ColorBarrido = FLinearColor::Black;
	double Abierto = 0;

private:
	void Rellena();
	bool Tecla(const FKey& T, bool bRepite);
	void Mueve(int32 Pasos);
	void Paseo(float Delta);

	UPROPERTY() TObjectPtr<ACameraActor> Ojo;
	UPROPERTY() TObjectPtr<UAudioComponent> Tema;
	TArray<ELatinaSurPantalla> Antes;
	int32 Plano = 0;
	float EnPlano = 0;
	float Recalcula = 0;
	bool bArrastra = false;
	FVector2D Agarre = FVector2D::ZeroVector;
	bool bEmpezada = false;
	bool bVestido = false;               // el cuerpo ya es el del protagonista
	bool bDelante = false;               // la ventana del juego es la que se está usando
	float Tope = -1;                     // fotogramas por segundo que tenía antes de cambiar de ventana
};
