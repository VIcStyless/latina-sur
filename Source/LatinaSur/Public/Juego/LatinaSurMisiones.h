#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurMisiones.generated.h"

class ALatinaSurAgente;
class ALatinaSurCoche;
class ALatinaSurMando;
class UStaticMeshComponent;

enum class ELatinaSurPaso : uint8 { Habla, Ve, Monta, Puertas, Persigue, Limpia, Recoge, Espera, Despista, Aterriza };
enum class ELatinaSurVa : uint8 { Como, APie, Bici, Coche, Avion };

struct FLatinaSurFrase { const TCHAR* Quien; const TCHAR* Dice; };

/** Un paso de un encargo. El lugar es una clave de lugares.csv o, en las puertas, de rutas.csv. */
struct FLatinaSurPaso
{
	ELatinaSurPaso Tipo;
	const TCHAR* Objetivo;
	const TCHAR* Lugar;
	float Radio = 4;                     // metros
	float Tiempo = 0;                    // segundos: el tope, o lo que hay que esperar
	int32 Que = 0;                       // modelo de vehículo, matones, nivel de aviso
	int32 Arma = 0;
	ELatinaSurVa Va = ELatinaSurVa::Como;
	TArray<FLatinaSurFrase> Frases;
};

struct FLatinaSurMision
{
	const TCHAR* Clave;
	const TCHAR* Nombre;
	const TCHAR* Detalle;
	int32 Quien;                         // protagonista, o -1 si vale cualquiera
	const TCHAR* Antes;                  // la que hay que haber hecho
	const TCHAR* Lugar;
	int32 Paga;
	bool bSecundaria;
	TArray<FLatinaSurPaso> Pasos;
};

/** La historia, los trabajos sueltos, los azulejos escondidos y las tiendas. Los textos están en LatinaSurHistoria.cpp. */
UCLASS()
class LATINASUR_API ALatinaSurMisiones : public AActor
{
	GENERATED_BODY()

public:
	struct FLugar { FString Nombre; FVector Donde; float Hacia; };
	struct FResumen { FString Nombre, Estado, Detalle; FVector Donde; bool bCerrada, bSecundaria, bHecha; };
	struct FGenero { FString Nombre, Detalle; int32 Precio; float Cura; int32 Arma, Balas; FString Destino; };   // Destino: un billete, y el lugar al que lleva
	struct FTienda { FString Nombre; FVector Donde; TArray<FGenero> Generos; bool bMetro = false; };

	ALatinaSurMisiones();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;

	static ALatinaSurMisiones* Del(const UWorld* Mundo);
	static const TArray<FLatinaSurMision>& Historia();

	/** La tecla E: empieza el encargo o entra en la tienda que haya al lado. */
	bool Toca();
	FString Consejo() const;

	bool Empieza(int32 Cual);
	void Falla(const FString& Porque);
	void Deja();
	bool EnMarcha() const { return Cual != INDEX_NONE; }

	bool Hablando() const { return Dicho < Dichos.Num(); }
	void Pasa();
	const FLatinaSurFrase* Frase() const { return Hablando() ? &Dichos[Dicho] : nullptr; }

	FString Objetivo() const;
	/** Segundos que quedan, o -1 si no hay prisa; y de 0 a 1 lo que lleva hecho de lo que esté haciendo. */
	float Queda() const { return Limite > 0 ? FMath::Max(0.f, Limite - Lleva) : -1; }
	float Avance() const { return Hecho; }
	bool Meta(FVector& Donde) const;

	TArray<FResumen> Lista() const;
	const FTienda& Tienda() const { return Tiendas[EnTienda]; }
	const TArray<FTienda>& LasTiendas() const { return Tiendas; }
	const FLugar* Lugar(const FString& Clave) const { return Lugares.Find(Clave); }
	const TArray<FVector>* Ruta(const FString& Clave) const { return Rutas.Find(Clave); }
	int32 Azulejos() const;

	/** Para las pruebas: da por hecho el paso en el que está. */
	void Salta();
	int32 Cual = INDEX_NONE, Paso = 0;

private:
	const FLatinaSurPaso& Ahora() const { return Historia()[Cual].Pasos[Paso]; }
	void Entra();
	void Sigue();
	void Acaba();
	void Limpia();
	bool Abierta(int32 K) const;
	bool Vale(ELatinaSurVa Va) const;
	void PonMarca(const FVector& Donde, float Radio, bool bAire);
	void Persigue(float Delta);
	ALatinaSurMando* Mando() const;

	UPROPERTY() TArray<TObjectPtr<AActor>> Puestos;                // lo que ha creado el encargo
	UPROPERTY() TArray<TObjectPtr<ALatinaSurAgente>> Matones;
	UPROPERTY() TObjectPtr<ALatinaSurCoche> Presa;
	UPROPERTY() TObjectPtr<AActor> Suyo;                           // el vehículo del encargo
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Marcas;   // de 0 a 2: la meta, la siguiente y el aro
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Letreros; // dónde empieza cada encargo
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Placas;   // los azulejos

	TMap<FString, FLugar> Lugares;
	TMap<FString, TArray<FVector>> Rutas;
	TArray<FTienda> Tiendas;
	TArray<FLatinaSurFrase> Dichos;
	TArray<FVector2D> Huida;
	int32 Dicho = 0, Puerta = 0, EnTienda = 0, EnHuida = 0;
	float QuedaFrase = 0, Lleva = 0, Limite = 0, Hecho = 0, Lejos = 0, Pegado = 0, Aguarda = 0, Total = 0, VPresa = 0, Late = 0;
	FVector Sitio = FVector::ZeroVector;
};
