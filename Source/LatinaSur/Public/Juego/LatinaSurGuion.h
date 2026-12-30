#pragma once

#include "Components/ActorComponent.h"
#include "LatinaSurGuion.generated.h"

class ACameraActor;
class ALatinaSurAvion;
class ALatinaSurBici;
class ALatinaSurCoche;
class ALatinaSurMando;
class ALatinaSurPersonaje;

/**
 * Hace solo lo que dice un guion, para probar el juego y sacar capturas sin nadie delante. Se lanza con -LSGuion=<fichero>.
 * Cada línea: segundos que espera, orden y lo que lleve detrás. Las órdenes están en LatinaSurGuion.cpp, en Haz().
 */
UCLASS()
class LATINASUR_API ULatinaSurGuion : public UActorComponent
{
	GENERATED_BODY()

public:
	ULatinaSurGuion();
	bool Empieza(const FString& Fichero);
	virtual void TickComponent(float Delta, ELevelTick Tipo, FActorComponentTickFunction* Esta) override;
	virtual void EndPlay(const EEndPlayReason::Type Por) override;

private:
	struct FLinea { float Espera; FString Orden; TArray<FString> Con; };
	struct FFigura { TWeakObjectPtr<AActor> Quien; FVector V; };

	bool Haz(const FString& Orden, const TArray<FString>& Con);
	void Apunta(const FString& Texto) const;
	void AcabaMedida();
	void Sigue(float Delta);
	void Rueda(float Delta);

	// El jugador automático, en LatinaSurJugador.cpp
	void Juega(float Delta);
	bool Encamina(const TArray<FVector>& Por, float Velocidad);
	void Empuja(ALatinaSurCoche& C);
	void Pelea(ALatinaSurMando& J, ALatinaSurPersonaje& Yo, bool bArma, float Delta);
	void PilotaHasta(ALatinaSurAvion& A, const FVector& Aro, float Delta);
	void Aterriza(ALatinaSurAvion& A, float Delta);

	APlayerController* Mando() const;
	ALatinaSurBici* Bici() const;

	UPROPERTY() TObjectPtr<ACameraActor> Camara;

	TArray<FLinea> Lineas;
	FString Nombre, Midiendo;
	TArray<float> Milisegundos;
	int32 Va = 0, Fallos = 0;
	float Falta = 0, Medida = 0, Andando = 0;
	FVector Meta = FVector::ZeroVector;
	TArray<FVector2D> Camino;
	int32 EnCamino = 0;
	float VCamino = 1100, Clavado = 0, Atras = 0;
	float Esperando = 0, Rodea = 0, RodeaPor = 0;       // detras de un coche parado: cuanto lleva, y lo que le queda de rodearlo
	FString Delante;                     // lo que le frena, para el registro
	bool bListo = false;

	FString JClave;
	float Jugando = 0, JEnPaso = 0, JPiensa = 0, JQuieto = 0, JAvisa = 0;
	int32 JPaso = -1, JVuelta = 0, JAyudas = 0, JAntes = -1;
	bool JBlindado = false;              // solo se miden la ruta y el tiempo: ni golpes, ni policía, ni física que saque al coche de su carril
	float JVeloz = 0;

	// El plano en marcha y lo que se graba, en Saved/Rodaje
	FVector PlanoDe = FVector::ZeroVector, PlanoA = FVector::ZeroVector;
	FRotator GiroDe = FRotator::ZeroRotator, GiroA = FRotator::ZeroRotator, Marco = FRotator::ZeroRotator;
	float AnguloDe = 60, AnguloA = 60;
	double Dura = 0, EnPlano = 0;
	bool bPegada = false, bVigila = false, bMarco = false;
	TArray<FFigura> Figuras;
	FString Graba;
	int32 Cuadro = 0;

	// Cámara de cine: cada fotograma es la media, en luz de verdad, de varias muestras tomadas con el obturador abierto
	void Acumula(int32 Ancho, int32 Alto, const TArray<FColor>& Pixeles);
	void Lente(float Hecho);
	void PonPaso();
	TArray<float> Luz;
	TUniquePtr<class IFileHandle> Rollo;
	FDelegateHandle Oye;
	float Fps = 24, Obturador = .5f, FocoDe = 0, FocoA = 0, Diafragma = 0, MasLuz = 0, Pulso = 0;
	int32 Muestras = 1, Muestra = 0;
	double Paso = 0;                     // lo que dura la imagen que viene al grabar, en segundos; 0, lo que tarde de verdad
	bool bPaso = false;
	FDelegateHandle Amanece;
};
