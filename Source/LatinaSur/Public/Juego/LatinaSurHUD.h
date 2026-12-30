#pragma once

#include "GameFramework/HUD.h"
#include "Fonts/SlateFontInfo.h"
#include "LatinaSurHUD.generated.h"

class ALatinaSurMando;
class UFont;
class UTexture2D;

/**
 * La interfaz: portada, menús, mapa y lo que se ve jugando. Placas de calle, azulejo y ladrillo del barrio; letra Barlow Condensed (OFL).
 * Todo se dibuja en unidades de una pantalla de 1080 líneas, así que vale igual para 16:9 y 21:9.
 */
UCLASS()
class LATINASUR_API ALatinaSurHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void BeginPlay() override;
	virtual void DrawHUD() override;
	void AlternaAyuda() { Ayuda = Ayuda > 0 ? 0 : 14; }

	/** Para el tráiler y las fotos. */
	bool bOculta = false;

private:
	enum class ELetra : uint8 { Media, Semi, Extra };
	enum class ELado : uint8 { Izquierda, Centro, Derecha };

	FSlateFontInfo Letra(ELetra Cual, float Tamano) const;
	FVector2D Mide(const FString& Texto, ELetra Cual, float Tamano) const;
	FVector2D Escribe(const FString& Texto, FVector2D P, ELetra Cual, float Tamano, const FLinearColor& Color, ELado Lado = ELado::Izquierda, bool bSombra = true);
	float Parrafo(const FString& Texto, FVector2D P, float Ancho, ELetra Cual, float Tamano, const FLinearColor& Color, ELado Lado = ELado::Izquierda);
	void Caja(FVector2D A, FVector2D Tamano, const FLinearColor& Color, float Redondo = 0);
	void Marco(FVector2D A, FVector2D Tamano, const FLinearColor& Color, float Grueso, float Redondo);
	void Poligono(const TArray<FVector2D>& P, const FLinearColor& Color);
	void Arco(FVector2D C, float R, float Grueso, float De, float A, const FLinearColor& Color);
	void Linea(FVector2D A, FVector2D B, const FLinearColor& Color, float Grueso);
	void Placa(const FString& Texto, FVector2D C, float Tamano);

	void Portada(const ALatinaSurMando& M);
	void Menu(ALatinaSurMando& M);
	void Mapa(ALatinaSurMando& M);
	void Controles();
	void Creditos();
	void Partida(ALatinaSurMando& M);
	void Minimapa(const ALatinaSurMando& M, FVector2D C, float R);
	void Opciones(ALatinaSurMando& M, FVector2D P, float Ancho, float Alto);
	void Carteles(const ALatinaSurMando& M);
	void Icono(int32 Cual, FVector2D C, float R, const FLinearColor& Color);

	UPROPERTY() TObjectPtr<UTexture2D> TMapa;
	UPROPERTY() TObjectPtr<UTexture2D> TRotulo;
	UPROPERTY() TObjectPtr<UFont> DeBase;

	FString Fuentes, Calle;
	FVector2D MapaDe = FVector2D(-281600, -281600);
	double MapaLado = 563200;
	double Situado = -1;
	float U = 1, W = 1920, H = 1080;             // píxeles por unidad y pantalla en unidades
	float Ayuda = 14, VidaVista = 100, AireVisto = 100, Golpe = 0;
};
