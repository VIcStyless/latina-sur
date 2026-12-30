#pragma once

#include "AsyncFunctionResult/AsyncFunctionResultStringArray.h"
#include "CoreMinimal.h"
#include "ToolsetRegistry/ToolsetDefinition.h"

#include "LatinaSurMapaToolset.generated.h"

class USkeleton;

/** Lo que ha entrado en el proyecto al importar un paquete. */
USTRUCT(BlueprintType)
struct FLatinaSurImportacion
{
	GENERATED_BODY()

	UPROPERTY() int32 Mallas = 0;

	UPROPERTY() int32 Triangulos = 0;

	/** Actores del nivel de la celda. 0 en una importación de modelos. */
	UPROPERTY() int32 Actores = 0;

	/** Árboles, farolas y demás copias de modelos. */
	UPROPERTY() int32 Copias = 0;

	UPROPERTY() float Segundos = 0.f;

	/** Lo que ha quedado incompleto: materiales o modelos que faltan, mallas que pierden triángulos. */
	UPROPERTY() TArray<FString> Avisos;
};

/** Resultado de medir el mapa con rayos. */
USTRUCT(BlueprintType)
struct FLatinaSurMedida
{
	GENERATED_BODY()

	/** Rayos que han dado con algo. */
	UPROPERTY() int32 Dan = 0;

	/** Materiales tocados. El fichero de salida guarda, por punto, su lugar en esta lista. */
	UPROPERTY() TArray<FString> Materiales;
};

/** Una vista que fotografiar. */
USTRUCT(BlueprintType)
struct FLatinaSurEncuadre
{
	GENERATED_BODY()

	/** Nombre del PNG, sin carpeta ni extensión. */
	UPROPERTY() FString Nombre;

	/** En centímetros del juego. */
	UPROPERTY() FVector Posicion = FVector::ZeroVector;

	UPROPERTY() FRotator Giro = FRotator::ZeroRotator;

	/** Campo de visión horizontal, en grados. */
	UPROPERTY() float Angulo = 75.f;

	/** Centímetros que abarca el ancho de la imagen en una vista sin perspectiva. 0 si es con perspectiva. */
	UPROPERTY() float AnchoOrto = 0.f;
};

/**
 * Mete en Unreal el mapa de Latina Sur que preparan los scripts de Herramientas/mapa: celdas de 256 m con su suelo, sus edificios y su
 * mobiliario, y los modelos que se repiten. Solo escribe en /Game/LatinaSur/Generado y se niega a pisar cambios hechos a mano.
 * También mide y fotografía el mapa abierto para compararlo con los datos oficiales.
 */
UCLASS(BlueprintType)
class LATINASUREDITOR_API ULatinaSurMapaToolset : public UToolsetDefinition
{
	GENERATED_BODY()

public:
	/**
	 * Rehace las mallas y el nivel de una celda desde Datos/procesados/celdas/<Celda>.lsc. Falla si hay abierto un nivel del juego.
	 * @param Celda Nombre de la celda, como E01_S00.
	 * @param bPisaCambios Si es falso, falla cuando algún fichero generado de la celda se ha tocado a mano.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static FLatinaSurImportacion ImportaCelda(const FString& Celda, bool bPisaCambios = false);

	/**
	 * Rehace los modelos que se repiten por el mapa desde Datos/procesados/celdas/modelos.lsc.
	 * @param bPisaCambios Si es falso, falla cuando algún modelo generado se ha tocado a mano.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static FLatinaSurImportacion ImportaModelos(bool bPisaCambios = false);

	/**
	 * Rehace el Madrid que se ve más allá del mapa (relieve, foto aérea y volúmenes de Catastro) en Generado/Horizonte, desde horizonte.lsc.
	 * @param bPisaCambios Rehace también lo que se haya tocado a mano. Si es falso y hay cambios a mano, falla.
	 * @return Cuánto se ha hecho.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static FLatinaSurImportacion ImportaHorizonte(bool bPisaCambios = false);

	/**
	 * Rehace las series de texturas provisionales desde Datos/procesados/texturas: T_LS_Superficies, T_LS_Huecos y T_LS_HuecosN.
	 * @return Rutas de las series.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static TArray<FString> ImportaTexturas();

	/**
	 * Hace que las animaciones de un esqueleto respeten las proporciones de cada cuerpo que lo comparte: los huesos conservan su largo y
	 * solo la cadera se mueve, a escala. No guarda el esqueleto.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Personas")
	static void ConservaProporciones(USkeleton* Esqueleto);

	/**
	 * Borra las mallas y el nivel generados de una celda.
	 * @param bPisaCambios Si es falso, falla cuando algún fichero generado de la celda se ha tocado a mano.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static void BorraCelda(const FString& Celda, bool bPisaCambios = false);

	/** Celdas que ya tienen nivel en el proyecto, por orden alfabético. */
	UFUNCTION(meta = (AICallable, AIAccessMode = "Read"), Category = "Latina Sur|Mapa")
	static TArray<FString> CeldasImportadas();

	/** Ficheros generados de la celda que no están como los dejó la última importación, relativos a Content. */
	UFUNCTION(meta = (AICallable, AIAccessMode = "Read"), Category = "Latina Sur|Mapa")
	static TArray<FString> CambiosAMano(const FString& Celda);

	/**
	 * Incrusta en el mapa abierto, que tiene que ser de World Partition, las celdas importadas que aún no estén. No guarda el mapa.
	 * @return Cuántas ha añadido.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static int32 ColocaCeldas();

	/**
	 * Mide el mapa abierto con rayos verticales, contra los triángulos que se ven.
	 * @param Puntos Fichero con dos float64 por punto: X e Y en centímetros del juego. Ruta relativa al proyecto.
	 * @param Salida Fichero que escribe, relativo al proyecto y dentro de Saved: para todos los puntos seguidos, la Z en centímetros (float64, NaN si no
	 * hay nada debajo), después el ID_3D municipal del edificio (int64, 0 si no es un edificio) y después qué es (uint8: 0 nada, 1 suelo, 2 edificio,
	 * 3 edificio del margen, 4 pieza suelta, 5 otra cosa) y el material (uint8, su lugar en la lista que devuelve; 255 si no hay).
	 * @param Etiqueta Si no está vacía, solo cuentan los actores con esa etiqueta, como «suelo».
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static FLatinaSurMedida MideDesdeArriba(const FString& Puntos, const FString& Salida, const FName Etiqueta = NAME_None);

	/**
	 * Fotografía el mapa abierto, o la partida si se está jugando, con su luz y su exposición. Pisa los PNG que ya existan con ese nombre.
	 * @param Carpeta Subcarpeta de Saved/Capturas donde los deja.
	 * @param Ancho En píxeles, hasta 4096.
	 * @param Alto En píxeles, hasta 4096.
	 * @param Fotogramas Los que deja pasar en cada vista para que se asienten la luz y las sombras.
	 * @param bSoloColor Color propio de los materiales, sin luces, sombras ni cielo.
	 * @return Rutas completas de los PNG, en el orden de los encuadres.
	 */
	UFUNCTION(meta = (AICallable), Category = "Latina Sur|Mapa")
	static UAsyncFunctionResultStringArray* Fotografia(const FString& Carpeta, const TArray<FLatinaSurEncuadre>& Encuadres, int32 Ancho = 1600, int32 Alto = 900, int32 Fotogramas = 24, bool bSoloColor = false);
};