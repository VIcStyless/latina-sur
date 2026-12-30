#pragma once

#include "GameFramework/Character.h"
#include "Juego/LatinaSurTrafico.h"
#include "LatinaSurPersonaje.generated.h"

class ALatinaSurAvion;
class ALatinaSurBici;
class UCameraComponent;
class ULatinaSurArmas;
class ULatinaSurCuerpo;
class USpringArmComponent;
class UStaticMeshComponent;
struct FInputActionValue;
struct FLatinaSurProtagonista;

/**
 * El protagonista, en tercera persona: anda, trota, corre, salta, trepa, pelea, apunta y se sube a bicis, coches y avionetas, con teclado y ratón
 * o con mando. El cuerpo lo crea Herramientas/blender/personas.py; las animaciones son las de las plantillas de Unreal.
 */
UCLASS()
class LATINASUR_API ALatinaSurPersonaje : public ACharacter
{
	GENERATED_BODY()

public:
	ALatinaSurPersonaje(const FObjectInitializer& Crea);

	virtual void BeginPlay() override;
	virtual void SetupPlayerInputComponent(UInputComponent* Entrada) override;
	virtual void PawnClientRestart() override;
	virtual void Tick(float Delta) override;
	virtual void Landed(const FHitResult& Toca) override;
	virtual float TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con) override;

	/** La bici, la avioneta o el coche que tiene al lado, si hay. */
	ALatinaSurBici* BiciCerca() const;
	ALatinaSurAvion* AvionCerca() const;
	FLatinaSurHallado CocheCerca() const;

	/** Lo que hace la tecla E, y cómo se llama aquí. */
	bool Usa();
	FString QueHay() const;

	/** Pone el cuerpo y las maneras de uno de los protagonistas. */
	void Encarna(const FLatinaSurProtagonista& Quien);
	void Levanta();
	void AbreParacaidas(const FVector& Velocidad);
	bool EnParacaidas() const { return bParacaidas; }

	/** Se encarama a lo que tenga delante, si puede. */
	bool Trepa();

	void Apunta(bool bSi);
	void Ataca(bool bSi);
	ULatinaSurCuerpo* Cuerpo() const;

	/** Lo que tiene la cámara detrás, si algo la acerca. Lo usan las pruebas. */
	FString QueTapaLaCamara() const;

	/** Hacia dónde apunta la cámara: el primer punto que toca. */
	FVector PuntoDeMira();

	UPROPERTY(VisibleAnywhere, Category = "Latina Sur")
	TObjectPtr<ULatinaSurArmas> Armas;

	float Vida = 100, Aliento = 100;
	bool bEnemigoEnMira = false;
	bool bIntocable = false;             // solo para rodar: no le hacen daño

	/** Velocidades en cm/s. */
	UPROPERTY(EditAnywhere, Category = "Latina Sur")
	float Andando = 170.f;

	UPROPERTY(EditAnywhere, Category = "Latina Sur")
	float Trotando = 480.f;

	UPROPERTY(EditAnywhere, Category = "Latina Sur")
	float Corriendo = 720.f;

private:
	void AlMover(const FInputActionValue& Valor);
	void AlMirar(const FInputActionValue& Valor);
	void PonVelocidad();

	UPROPERTY(VisibleAnywhere, Category = "Latina Sur")
	TObjectPtr<USpringArmComponent> Brazo;

	UPROPERTY(VisibleAnywhere, Category = "Latina Sur")
	TObjectPtr<UCameraComponent> Camara;

	UPROPERTY() TObjectPtr<UStaticMeshComponent> Tela;

	bool bCamaraEncima = false, bCorre = false, bPasea = false, bCansado = false, bParacaidas = false;
	bool bQuiereApuntar = false, bAtaca = false;
	float Alzada = 0, Curado = 0, Pisada = 0, Trepando = -1, TrepaDura = .5f, Ligereza = 1, Aguante = 1;
	FVector TrepaDe = FVector::ZeroVector, TrepaA = FVector::ZeroVector;
};
