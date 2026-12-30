#include "Juego/LatinaSurHUD.h"

#include "CanvasItem.h"
#include "Engine/Canvas.h"
#include "Engine/Font.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Juego/LatinaSurAgente.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurModoJuego.h"
#include "Juego/LatinaSurPartida.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

namespace
{
	const FLinearColor Ladrillo = FLinearColor::FromSRGBColor(FColor(180, 82, 58)), Crema = FLinearColor::FromSRGBColor(FColor(243, 233, 220)), Toldo = FLinearColor::FromSRGBColor(FColor(31, 91, 67)),
		Noche = FLinearColor::FromSRGBColor(FColor(20, 32, 43)), Amarillo = FLinearColor::FromSRGBColor(FColor(242, 182, 50)), Azul = FLinearColor::FromSRGBColor(FColor(38, 78, 134)), Rojo = FLinearColor::FromSRGBColor(FColor(206, 52, 40));
	FLinearColor Con(FLinearColor C, float A) { C.A *= A; return C; }
}

void ALatinaSurHUD::BeginPlay()
{
	Super::BeginPlay();
	Fuentes = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("LatinaSur/Interfaz/Fuentes/"));
	// El motor no dibuja nada si no va también una fuente suya, aunque la letra que se use sea la nuestra
	DeBase = LoadObject<UFont>(nullptr, TEXT("/Engine/EngineFonts/Roboto.Roboto"));
	TMapa = LoadObject<UTexture2D>(nullptr, TEXT("/Game/LatinaSur/Generado/Interfaz/T_Mapa"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	TRotulo = LoadObject<UTexture2D>(nullptr, TEXT("/Game/LatinaSur/Generado/Interfaz/T_Rotulo"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	FString Texto;
	TArray<FString> V;
	if (FFileHelper::LoadFileToString(Texto, *(FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos/mapa.csv"))) && Texto.TrimStartAndEnd().ParseIntoArray(V, TEXT(";")) >= 3)
	{
		MapaDe = FVector2D(FCString::Atod(*V[0]), FCString::Atod(*V[1]));
		MapaLado = FCString::Atod(*V[2]);
	}
}

// --- Herramientas de dibujo -----------------------------------------------------------------------------------------

FSlateFontInfo ALatinaSurHUD::Letra(ELetra Cual, float Tamano) const
{
	static const TCHAR* Nombres[] = {TEXT("BarlowCondensed-Medium.ttf"), TEXT("BarlowCondensed-SemiBold.ttf"), TEXT("BarlowCondensed-ExtraBold.ttf")};
	return FSlateFontInfo(Fuentes / Nombres[int32(Cual)], FMath::Max(6.f, Tamano * U * .75f));
}

FVector2D ALatinaSurHUD::Mide(const FString& Texto, ELetra Cual, float Tamano) const
{
	return FVector2D(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Texto, Letra(Cual, Tamano))) / U;
}

FVector2D ALatinaSurHUD::Escribe(const FString& Texto, FVector2D P, ELetra Cual, float Tamano, const FLinearColor& Color, ELado Lado, bool bSombra)
{
	const FVector2D M = Mide(Texto, Cual, Tamano);
	P.X -= Lado == ELado::Centro ? M.X / 2 : Lado == ELado::Derecha ? M.X : 0;
	FCanvasTextItem T(P * U, FText::FromString(Texto), Letra(Cual, Tamano), Color);
	T.Font = DeBase;
	T.BlendMode = SE_BLEND_Translucent;
	if (bSombra)
	{
		T.EnableShadow(FLinearColor(0, 0, 0, .55f * Color.A), FVector2D(1.6, 1.6) * U);
	}
	Canvas->DrawItem(T);
	return M;
}

/** Parte el texto en líneas que quepan. Devuelve lo que ocupa a lo alto. */
float ALatinaSurHUD::Parrafo(const FString& Texto, FVector2D P, float Ancho, ELetra Cual, float Tamano, const FLinearColor& Color, ELado Lado)
{
	const float Salto = Tamano * 1.18f;
	const float De = P.Y;
	TArray<FString> Lineas;
	Texto.ParseIntoArray(Lineas, TEXT("\n"), false);
	for (const FString& L : Lineas)
	{
		TArray<FString> Palabras;
		L.ParseIntoArrayWS(Palabras);
		FString Va;
		for (const FString& X : Palabras)
		{
			const FString Prueba = Va.IsEmpty() ? X : Va + TEXT(" ") + X;
			if (!Va.IsEmpty() && Mide(Prueba, Cual, Tamano).X > Ancho)
			{
				Escribe(Va, P, Cual, Tamano, Color, Lado);
				P.Y += Salto;
				Va = X;
			}
			else
			{
				Va = Prueba;
			}
		}
		Escribe(Va, P, Cual, Tamano, Color, Lado);
		P.Y += Salto;
	}
	return P.Y - De;
}

void ALatinaSurHUD::Poligono(const TArray<FVector2D>& P, const FLinearColor& Color)
{
	TArray<FCanvasUVTri> T;
	for (int32 k = 1; k + 1 < P.Num(); ++k)
	{
		FCanvasUVTri& X = T.AddDefaulted_GetRef();
		X.V0_Pos = P[0] * U;
		X.V1_Pos = P[k] * U;
		X.V2_Pos = P[k + 1] * U;
		X.V0_Color = X.V1_Color = X.V2_Color = Color;
	}
	FCanvasTriangleItem Item(T, GWhiteTexture);
	Item.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Item);
}

void ALatinaSurHUD::Caja(FVector2D A, FVector2D Tamano, const FLinearColor& Color, float Redondo)
{
	if (Redondo <= .5f)
	{
		FCanvasTileItem T(A * U, GWhiteTexture, Tamano * U, Color);
		T.BlendMode = SE_BLEND_Translucent;
		Canvas->DrawItem(T);
		return;
	}
	Redondo = FMath::Min3(double(Redondo), Tamano.X / 2, Tamano.Y / 2);
	TArray<FVector2D> P;
	const FVector2D B = A + Tamano;
	const FVector2D C[4] = {FVector2D(B.X - Redondo, A.Y + Redondo), FVector2D(B.X - Redondo, B.Y - Redondo), FVector2D(A.X + Redondo, B.Y - Redondo), FVector2D(A.X + Redondo, A.Y + Redondo)};
	for (int32 k = 0; k < 4; ++k)
	{
		for (int32 j = 0; j <= 6; ++j)
		{
			const float G = FMath::DegreesToRadians(-90.f + 90 * k + 15 * j);
			P.Add(C[k] + FVector2D(FMath::Cos(G), FMath::Sin(G)) * Redondo);
		}
	}
	Poligono(P, Color);
}

void ALatinaSurHUD::Marco(FVector2D A, FVector2D Tamano, const FLinearColor& Color, float G, float R)
{
	const FVector2D B = A + Tamano;
	Caja(FVector2D(A.X + R, A.Y), FVector2D(Tamano.X - 2 * R, G), Color);
	Caja(FVector2D(A.X + R, B.Y - G), FVector2D(Tamano.X - 2 * R, G), Color);
	Caja(FVector2D(A.X, A.Y + R), FVector2D(G, Tamano.Y - 2 * R), Color);
	Caja(FVector2D(B.X - G, A.Y + R), FVector2D(G, Tamano.Y - 2 * R), Color);
	if (R > 0)
	{
		Arco(FVector2D(B.X - R, A.Y + R), R - G / 2, G, 0, 90, Color);
		Arco(FVector2D(B.X - R, B.Y - R), R - G / 2, G, 90, 180, Color);
		Arco(FVector2D(A.X + R, B.Y - R), R - G / 2, G, 180, 270, Color);
		Arco(FVector2D(A.X + R, A.Y + R), R - G / 2, G, 270, 360, Color);
	}
}

/** Grados desde arriba, como las agujas del reloj. */
void ALatinaSurHUD::Arco(FVector2D C, float R, float G, float De, float A, const FLinearColor& Color)
{
	if (A - De < .2f)
	{
		return;
	}
	const int32 N = FMath::Max(2, FMath::CeilToInt32((A - De) / 5));
	TArray<FCanvasUVTri> T;
	auto P = [&](float Grados, float Radio) { const float X = FMath::DegreesToRadians(Grados - 90); return (C + FVector2D(FMath::Cos(X), FMath::Sin(X)) * Radio) * U; };
	for (int32 k = 0; k < N; ++k)
	{
		const float A0 = De + (A - De) * k / N, A1 = De + (A - De) * (k + 1) / N;
		FCanvasUVTri X, Y;
		X.V0_Pos = P(A0, R - G / 2);
		X.V1_Pos = P(A0, R + G / 2);
		X.V2_Pos = P(A1, R + G / 2);
		Y.V0_Pos = X.V0_Pos;
		Y.V1_Pos = X.V2_Pos;
		Y.V2_Pos = P(A1, R - G / 2);
		X.V0_Color = X.V1_Color = X.V2_Color = Y.V0_Color = Y.V1_Color = Y.V2_Color = Color;
		T.Add(X);
		T.Add(Y);
	}
	FCanvasTriangleItem Item(T, GWhiteTexture);
	Item.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Item);
}

void ALatinaSurHUD::Linea(FVector2D A, FVector2D B, const FLinearColor& Color, float G)
{
	const FVector2D D = (B - A).GetSafeNormal(), N(-D.Y * G / 2, D.X * G / 2);
	Poligono({A + N, B + N, B - N, A - N}, Color);
}

/** Placa de calle esmaltada: fondo crema, filo azul y letra azul. */
void ALatinaSurHUD::Placa(const FString& Texto, FVector2D C, float Tamano)
{
	const FVector2D M = Mide(Texto, ELetra::Semi, Tamano), T(M.X + Tamano * 1.3f, Tamano * 1.62f), A = C - T / 2;
	Caja(A + FVector2D(2, 3), T, FLinearColor(0, 0, 0, .35f), 5);
	Caja(A, T, Crema, 5);
	Marco(A + FVector2D(3, 3), T - FVector2D(6, 6), Azul, 2, 3);
	Escribe(Texto, FVector2D(C.X, C.Y - M.Y / 2), ELetra::Semi, Tamano, Azul, ELado::Centro, false);
}

/** 0 yo, 1 encargo, 2 suelto, 3 tienda, 4 sitio, 5 meta, 6 patrulla, 7 avioneta */
void ALatinaSurHUD::Icono(int32 Cual, FVector2D C, float R, const FLinearColor& Color)
{
	auto Disco = [&](float Radio, const FLinearColor& Tinta) { TArray<FVector2D> P; for (int32 k = 0; k < 20; ++k) { const float G = UE_TWO_PI * k / 20; P.Add(C + FVector2D(FMath::Cos(G), FMath::Sin(G)) * Radio); } Poligono(P, Tinta); };
	auto Rombo = [&](float Radio, const FLinearColor& Tinta) { Poligono({C + FVector2D(0, -Radio), C + FVector2D(Radio, 0), C + FVector2D(0, Radio), C + FVector2D(-Radio, 0)}, Tinta); };
	switch (Cual)
	{
	case 1:
		Caja(C - FVector2D(R, R), FVector2D(2 * R, 2 * R), Noche, 3);
		Caja(C - FVector2D(R - 2, R - 2), FVector2D(2 * R - 4, 2 * R - 4), Color, 2);
		Escribe(TEXT("!"), C - FVector2D(0, R * 1.04f), ELetra::Extra, R * 1.7f, Noche, ELado::Centro, false);
		break;
	case 2:
		Disco(R, Noche);
		Disco(R - 2, Color);
		break;
	case 3:
		Disco(R, Noche);
		Disco(R - 2, Toldo);
		Escribe(TEXT("€"), C - FVector2D(0, R * .86f), ELetra::Extra, R * 1.4f, Crema, ELado::Centro, false);
		break;
	case 4:
		Rombo(R, Noche);
		Rombo(R - 3, Color);
		break;
	case 5:
		Disco(R, Noche);
		Disco(R - 2, Color);
		Disco(R * .36f, Noche);
		break;
	default:
		Disco(R, Noche);
		Disco(R - 2, Color);
		if (Cual == 7)
		{
			Linea(C - FVector2D(R * .6f, 0), C + FVector2D(R * .6f, 0), Noche, 3);
			Linea(C - FVector2D(0, R * .6f), C + FVector2D(0, R * .6f), Noche, 3);
		}
		else if (Cual == 8)
		{
			Escribe(TEXT("M"), C - FVector2D(0, R * .86f), ELetra::Extra, R * 1.4f, Noche, ELado::Centro, false);
		}
	}
}

// --- Menús ----------------------------------------------------------------------------------------------------------

void ALatinaSurHUD::Opciones(ALatinaSurMando& M, FVector2D P, float Ancho, float Alto)
{
	// Si no caben todas, la lista se desliza para que se vea la elegida
	const int32 Caben = FMath::Max(1, FMath::FloorToInt32((H - P.Y - 90) / Alto));
	const int32 De = FMath::Clamp(M.Elegida - Caben + 2, 0, FMath::Max(0, M.Opciones.Num() - Caben));
	for (int32 k = 0; k < M.Opciones.Num(); ++k)
	{
		FLatinaSurOpcion& O = M.Opciones[k];
		if (k < De || k >= De + Caben)
		{
			O.Caja = FBox2D(ForceInit);
			continue;
		}
		const FVector2D A(P.X, P.Y + (k - De) * Alto), T(Ancho, Alto - 8);
		O.Caja = FBox2D(A * U, (A + T) * U);
		const bool bEsta = k == M.Elegida;
		const float Letras = Alto * .52f;
		if (bEsta)
		{
			Caja(A + FVector2D(2, 3), T, FLinearColor(0, 0, 0, .3f), 6);
			Caja(A, T, Crema, 6);
			Marco(A + FVector2D(4, 4), T - FVector2D(8, 8), Azul, 2, 4);
		}
		const FLinearColor Tinta = Con(bEsta ? Azul : Crema, O.bApagada ? .45f : 1);
		Escribe(O.Texto, A + FVector2D(22, (T.Y - Letras * 1.22f) / 2), ELetra::Semi, Letras, Tinta, ELado::Izquierda, !bEsta);
		if (!O.Valor.IsEmpty())
		{
			Escribe(O.Cambia && bEsta ? TEXT("‹  ") + O.Valor + TEXT("  ›") : O.Valor, A + FVector2D(T.X - 22, (T.Y - Letras * 1.1f) / 2), ELetra::Media, Letras * .86f, Tinta, ELado::Derecha, !bEsta);
		}
	}
}

void ALatinaSurHUD::Portada(const ALatinaSurMando& M)
{
	const float T = FMath::Clamp(float(FPlatformTime::Seconds() - M.Abierto) / .7f, 0.f, 1.f);
	// Un lienzo de ladrillo a la izquierda, a soga y tizón, que entra desde el borde
	const float Ancho = 560 * FMath::InterpEaseOut(0.f, 1.f, T, 3);
	Caja(FVector2D(0, 0), FVector2D(Ancho, H), Con(FLinearColor::FromSRGBColor(FColor(122, 52, 38)), .94f));
	const float Fila = 27, Largo = 88;
	for (int32 f = 0; f * Fila < H; ++f)
	{
		const float Y = f * Fila;
		for (float X = f % 2 ? -Largo / 2 : 0; X < Ancho; X += Largo)
		{
			const float A = FMath::Max(0.f, X + 2), B = FMath::Min(Ancho, X + Largo - 2);
			const uint32 S = GetTypeHash(FIntPoint(f, int32(X)));
			if (B > A)
			{
				Caja(FVector2D(A, Y + 2), FVector2D(B - A, Fila - 4), Con(FMath::Lerp(Ladrillo, FLinearColor::FromSRGBColor(FColor(150, 62, 44)), (S % 97) / 97.f), .92f));
			}
		}
	}
	Caja(FVector2D(Ancho - 5, 0), FVector2D(5, H), Crema);
	if (T < 1)
	{
		return;
	}
	const float RW = 470;
	if (TRotulo)
	{
		const float RH = RW * TRotulo->GetSizeY() / FMath::Max(1.f, float(TRotulo->GetSizeX()));
		FCanvasTileItem X(FVector2D(44, 74) * U, TRotulo->GetResource(), FVector2D(RW, RH) * U, FLinearColor::White);
		X.BlendMode = SE_BLEND_Translucent;
		Canvas->DrawItem(X);
	}
	else
	{
		Escribe(TEXT("LATINA SUR"), FVector2D(48, 90), ELetra::Extra, 104, Crema);
	}
	Escribe(TEXT("Las Águilas y Aluche, Madrid"), FVector2D(52, 292), ELetra::Media, 27, Crema);
	Opciones(const_cast<ALatinaSurMando&>(M), FVector2D(44, 372), 470, 66);
	if (M.Opciones.IsValidIndex(M.Elegida))
	{
		Parrafo(M.Opciones[M.Elegida].Detalle, FVector2D(56, H - 150), 440, ELetra::Media, 25, Con(Crema, .9f));
	}
	Escribe(TEXT("Personas, marcas y rótulos inventados · © Ayuntamiento de Madrid, IGN y colaboradores de OpenStreetMap"), FVector2D(W - 28, H - 40), ELetra::Media, 17, Con(Crema, .75f), ELado::Derecha);
}

void ALatinaSurHUD::Menu(ALatinaSurMando& M)
{
	Caja(FVector2D(0, 0), FVector2D(W, H), Con(Noche, .72f));
	Caja(FVector2D(0, 0), FVector2D(16, H), Ladrillo);
	Escribe(M.Titulo, FVector2D(90, 66), ELetra::Extra, 74, Crema);
	Caja(FVector2D(92, 160), FVector2D(120, 6), Ladrillo);
	const ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	if (P)
	{
		Escribe(FString::Printf(TEXT("%s   ·   %d €   ·   %d de 12 azulejos"), *FString(P->Protagonista().Nombre), P->Datos->Estados[P->Datos->Quien].Dinero, P->Datos->Azulejos.Num()), FVector2D(W - 70, 92), ELetra::Semi, 28, Con(Crema, .85f), ELado::Derecha);
	}
	if (M.Pantalla == ELatinaSurPantalla::Controles)
	{
		Controles();
		return;
	}
	if (M.Pantalla == ELatinaSurPantalla::Creditos)
	{
		Creditos();
		return;
	}
	Opciones(M, FVector2D(90, 210), 640, M.Opciones.Num() > 11 ? 54 : 64);
	if (M.Opciones.IsValidIndex(M.Elegida))
	{
		Parrafo(M.Opciones[M.Elegida].Detalle, FVector2D(800, 226), FMath::Min(620.f, W - 880), ELetra::Media, 32, Crema);
	}
	Escribe(TEXT("Flechas o ratón para elegir     Intro para aceptar     Esc para volver"), FVector2D(90, H - 62), ELetra::Media, 22, Con(Crema, .7f));
}

void ALatinaSurHUD::Controles()
{
	struct FGrupo { const TCHAR* Titulo; TArray<TPair<const TCHAR*, const TCHAR*>> Filas; };
	static const TArray<FGrupo> Grupos = {
		{TEXT("A pie"), {{TEXT("W A S D"), TEXT("Moverse")}, {TEXT("Mayús"), TEXT("Correr")}, {TEXT("Alt"), TEXT("Pasear")}, {TEXT("Espacio"), TEXT("Saltar y trepar")}, {TEXT("E"), TEXT("Subir, entrar, hablar")}, {TEXT("Botón derecho"), TEXT("Apuntar")}, {TEXT("Botón izquierdo"), TEXT("Golpear o disparar")}, {TEXT("Rueda, 1 a 3"), TEXT("Cambiar de arma")}, {TEXT("R"), TEXT("Recargar")}}},
		{TEXT("En coche y en bici"), {{TEXT("W S"), TEXT("Acelerar y frenar")}, {TEXT("A D"), TEXT("Girar")}, {TEXT("Espacio"), TEXT("Freno de mano, o salto en bici")}, {TEXT("Mayús"), TEXT("Esprintar en bici")}, {TEXT("R"), TEXT("Radio")}, {TEXT("F"), TEXT("Claxon")}, {TEXT("E"), TEXT("Bajarse")}}},
		{TEXT("En avioneta"), {{TEXT("W S"), TEXT("Gas")}, {TEXT("Ratón"), TEXT("Hacia dónde volar")}, {TEXT("A D"), TEXT("Alabeo; en tierra, girar")}, {TEXT("Espacio"), TEXT("Frenos")}, {TEXT("E"), TEXT("Bajarse o saltar en paracaídas")}}},
		{TEXT("Siempre"), {{TEXT("M"), TEXT("Mapa")}, {TEXT("T"), TEXT("Teléfono")}, {TEXT("C"), TEXT("Cambiar de protagonista")}, {TEXT("H"), TEXT("Ayuda")}, {TEXT("Esc o P"), TEXT("Pausa")}}},
	};
	const float Col = FMath::Min(560.f, (W - 180) / 3);
	for (int32 g = 0; g < Grupos.Num(); ++g)
	{
		FVector2D P(90 + Col * (g == 3 ? 2 : g), g == 3 ? 560 : 215);
		Escribe(Grupos[g].Titulo, P, ELetra::Extra, 34, Amarillo);
		P.Y += 56;
		for (const auto& F : Grupos[g].Filas)
		{
			const FVector2D T = Mide(F.Key, ELetra::Semi, 24);
			Caja(P + FVector2D(0, 2), FVector2D(T.X + 22, 36), Con(Crema, .95f), 5);
			Escribe(F.Key, P + FVector2D(11, 4), ELetra::Semi, 24, Noche, ELado::Izquierda, false);
			Escribe(F.Value, P + FVector2D(FMath::Max(168.0, T.X + 38), 4), ELetra::Media, 25, Crema);
			P.Y += 47;
		}
	}
	Escribe(TEXT("También se juega con mando. Esc para volver"), FVector2D(90, H - 62), ELetra::Media, 22, Con(Crema, .7f));
}

void ALatinaSurHUD::Creditos()
{
	static const TPair<const TCHAR*, const TCHAR*> Filas[] = {
		{TEXT("El barrio"), TEXT("Edificios, calles, árboles y mobiliario: © Ayuntamiento de Madrid, datos abiertos (CC BY 4.0). Relieve y foto aérea: Instituto Geográfico Nacional, PNOA (CC BY 4.0 scne.es). Años y plantas: Dirección General del Catastro. Carriles, sentidos y semáforos: © colaboradores de OpenStreetMap (ODbL, openstreetmap.org/copyright).")},
		{TEXT("Lo inventado"), TEXT("La historia, los personajes, las tiendas, las marcas, la música, los sonidos, los coches y las avionetas están hechos para este juego. Los interiores son una interpretación, no un plano. No sale ninguna persona real.")},
		{TEXT("Con ayuda de"), TEXT("Personas: MakeHuman (CC0). Texturas: Poly Haven (CC0). Letra: Barlow Condensed (SIL Open Font License 1.1).")},
		{TEXT("El motor"), TEXT("Latina Sur usa Unreal® Engine. Unreal® es una marca o marca registrada de Epic Games, Inc. en Estados Unidos y en otros países. Unreal® Engine, Copyright 1998-2026, Epic Games, Inc. Todos los derechos reservados.")},
	};
	float Y = 226;
	for (const auto& F : Filas)
	{
		Escribe(F.Key, FVector2D(90, Y), ELetra::Extra, 34, Amarillo);
		Y += FMath::Max(48.f, Parrafo(F.Value, FVector2D(400, Y + 3), FMath::Min(1180.f, W - 480), ELetra::Media, 29, Crema)) + 40;
	}
	Escribe(TEXT("Un juego gratuito, sin relación con el Ayuntamiento, Metro, Renfe ni las empresas del barrio. Esc para volver"), FVector2D(90, H - 62), ELetra::Media, 22, Con(Crema, .7f));
}

void ALatinaSurHUD::Mapa(ALatinaSurMando& M)
{
	Caja(FVector2D(0, 0), FVector2D(W, H), FLinearColor::FromSRGBColor(FColor(226, 216, 198)));
	const double K = H / M.Alto;                                                                  // unidades por cm
	const FVector2D Medio(W / 2, H / 2);
	auto A = [&](const FVector& P) { return Medio + (FVector2D(P) - M.Centro) * K; };
	if (TMapa)
	{
		const FVector2D P0 = Medio + (MapaDe - M.Centro) * K;
		FCanvasTileItem T(P0 * U, TMapa->GetResource(), FVector2D(MapaLado, MapaLado) * K * U, FLinearColor::White);
		T.BlendMode = SE_BLEND_Opaque;
		Canvas->DrawItem(T);
	}
	const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	const FBox2D Dentro(FVector2D(20, 90), FVector2D(W - 20, H - 80));
	// Nombres de calle: cada una una vez, en su tramo más largo a la vista
	if (Red && M.Alto < 210000)
	{
		TMap<int32, TPair<double, FVector2D>> Mejor;
		TMap<int32, float> Giro;
		for (const ULatinaSurRed::FTramoCalle& T : Red->TramosCalle)
		{
			const FVector2D X = A(FVector((T.A + T.B) / 2, 0));
			const double L = FVector2D::Distance(T.A, T.B);
			if (Dentro.IsInside(X))
			{
				TPair<double, FVector2D>& Q = Mejor.FindOrAdd(T.Calle, {0, FVector2D::ZeroVector});
				if (L > Q.Key)
				{
					Q = {L, X};
					const FVector2D D = T.B - T.A;
					float G = FMath::RadiansToDegrees(FMath::Atan2(float(D.Y), float(D.X)));
					Giro.Add(T.Calle, G > 90 ? G - 180 : G < -90 ? G + 180 : G);
				}
			}
		}
		TArray<FBox2D> Ya;
		Mejor.ValueSort([](const TPair<double, FVector2D>& X, const TPair<double, FVector2D>& Y) { return X.Key > Y.Key; });
		for (const auto& Q : Mejor)
		{
			const FString& N = Red->NombresCalle[Q.Key];
			const float Tam = 19;
			const FVector2D T = Mide(N, ELetra::Semi, Tam);
			const float G = FMath::DegreesToRadians(Giro[Q.Key]);
			const FVector2D Medida(FMath::Abs(T.X * FMath::Cos(G)) + FMath::Abs(T.Y * FMath::Sin(G)), FMath::Abs(T.X * FMath::Sin(G)) + FMath::Abs(T.Y * FMath::Cos(G)));
			const FBox2D B(Q.Value.Value - Medida * .5, Q.Value.Value + Medida * .5);
			if (Q.Value.Key * K < T.X * .22f || Ya.ContainsByPredicate([&B](const FBox2D& X) { return X.Intersect(B); }) || Ya.Num() > 46)
			{
				continue;
			}
			Ya.Add(B);
			FCanvasTextItem X(-T * .5 * U, FText::FromString(N), Letra(ELetra::Semi, Tam), FLinearColor::FromSRGBColor(FColor(70, 58, 50)));
			X.Font = DeBase;
			X.BlendMode = SE_BLEND_Translucent;
			X.bOutlined = false;
			Canvas->Canvas->PushRelativeTransform(FTranslationMatrix(FVector(Q.Value.Value * U, 0)).InverseFast().Inverse());
			Canvas->Canvas->PushRelativeTransform(FRotationMatrix(FRotator(0, Giro[Q.Key], 0)));
			Canvas->DrawItem(X);
			Canvas->Canvas->PopTransform();
			Canvas->Canvas->PopTransform();
		}
	}
	for (int32 k = 0; k + 1 < M.Ruta.Num(); ++k)
	{
		Linea(A(FVector(M.Ruta[k], 0)), A(FVector(M.Ruta[k + 1], 0)), Ladrillo, 7);
	}
	if (M.bMarca)
	{
		Icono(5, A(M.Meta), 14, Ladrillo);
	}
	const ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
	const FVector2D Raton = M.Raton / U;
	FString Letrero;
	FVector2D Donde = FVector2D::ZeroVector;
	if (E)
	{
		for (const ALatinaSurMisiones::FTienda& T : E->LasTiendas())
		{
			const FVector2D X = A(T.Donde);
			Icono(T.bMetro ? 8 : 3, X, 13, T.bMetro ? Amarillo : Toldo);
			if (FVector2D::Distance(X, Raton) < 18)
			{
				Letrero = T.Nombre;
				Donde = X;
			}
		}
		for (const ALatinaSurMisiones::FResumen& R : E->Lista())
		{
			if (R.bCerrada)
			{
				continue;
			}
			const FVector2D X = A(R.Donde);
			Icono(R.bSecundaria ? 2 : 1, X, R.bSecundaria ? 11 : 15, R.bSecundaria ? FLinearColor::FromSRGBColor(FColor(86, 156, 190)) : Amarillo);
			if (FVector2D::Distance(X, Raton) < 18)
			{
				Letrero = R.Nombre;
				Donde = X;
			}
		}
	}
	M.Sitio = INDEX_NONE;
	if (const ALatinaSurModoJuego* Modo = GetWorld()->GetAuthGameMode<ALatinaSurModoJuego>())
	{
		for (int32 k = 0; k < Modo->Sitios.Num(); ++k)
		{
			const FVector2D X = A(Modo->Sitios[k].Donde);
			const bool bEsta = FVector2D::Distance(X, Raton) < 22;
			Icono(4, X, bEsta ? 19 : 15, bEsta ? Amarillo : Crema);
			if (bEsta)
			{
				M.Sitio = k;
				Letrero = Modo->Sitios[k].Nombre;
				Donde = X;
			}
		}
	}
	if (const APawn* Q = GetOwningPawn())
	{
		const FVector2D X = A(Q->GetActorLocation());
		const float G = FMath::DegreesToRadians(Q->GetActorRotation().Yaw);
		const FVector2D F(FMath::Cos(G), FMath::Sin(G)), D(-F.Y, F.X);
		Poligono({X + F * 21, X + D * 14 - F * 13, X - F * 6, X - D * 14 - F * 13}, Noche);
		Poligono({X + F * 16, X + D * 10 - F * 9.5, X - F * 4, X - D * 10 - F * 9.5}, Rojo);
	}
	if (!Letrero.IsEmpty())
	{
		Placa(Letrero, Donde - FVector2D(0, 44), 24);
	}
	Caja(FVector2D(0, 0), FVector2D(W, 76), Con(Noche, .9f));
	Caja(FVector2D(0, 76), FVector2D(W, 5), Ladrillo);
	Escribe(TEXT("Mapa"), FVector2D(40, 8), ELetra::Extra, 48, Crema);
	const FVector2D Bajo = M.Centro + (Raton - Medio) / K;
	if (Red)
	{
		Escribe(Red->Calle(FVector(Bajo, 0), 3500), FVector2D(W - 40, 20), ELetra::Semi, 30, Crema, ELado::Derecha);
	}
	Caja(FVector2D(0, H - 58), FVector2D(W, 58), Con(Noche, .9f));
	Escribe(TEXT("Clic: marcar el camino     Arrastrar: mover     Rueda: acercar     Intro sobre un sitio: ir en taxi, 6 €     Clic derecho: quitar la marca     Esc: volver"), FVector2D(W / 2, H - 45), ELetra::Media, 23, Crema, ELado::Centro);
	// Escala: siempre un número redondo
	double Metros = 1000;
	for (double X : {50., 100., 200., 500., 1000.})
	{
		if (X * 100 * K > 90)
		{
			Metros = X;
			break;
		}
	}
	const float L = float(Metros * 100 * K);
	Caja(FVector2D(40, H - 92), FVector2D(L, 5), Noche);
	Escribe(FString::Printf(TEXT("%.0f m"), Metros), FVector2D(40, H - 126), ELetra::Semi, 23, Noche, ELado::Izquierda, false);
}

// --- Jugando --------------------------------------------------------------------------------------------------------

void ALatinaSurHUD::Minimapa(const ALatinaSurMando& M, FVector2D C, float R)
{
	const APawn* Q = GetOwningPawn();
	if (!Q)
	{
		return;
	}
	const FVector P = Q->GetActorLocation();
	const float Gira = FMath::DegreesToRadians(-M.PlayerCameraManager->GetCameraRotation().Yaw - 90);
	const float Cos = FMath::Cos(Gira), Sin = FMath::Sin(Gira);
	const ALatinaSurAvion* Avion = Cast<ALatinaSurAvion>(Q);
	const double Alcance = Avion ? 60000 : Q->IsA<ALatinaSurCoche>() ? 20000 : 12500;                      // cm del centro al borde
	const double K = R / Alcance;
	auto A = [&](const FVector2D& X) { const FVector2D D = (X - FVector2D(P)) * K; return C + FVector2D(D.X * Cos - D.Y * Sin, D.X * Sin + D.Y * Cos); };
	TArray<FVector2D> Disco;
	for (int32 k = 0; k < 48; ++k)
	{
		const float G = UE_TWO_PI * k / 48;
		Disco.Add(C + FVector2D(FMath::Cos(G), FMath::Sin(G)) * (R + 9));
	}
	Poligono(Disco, Con(Noche, .78f));
	if (TMapa)
	{
		TArray<FCanvasUVTri> T;
		for (int32 k = 0; k < 48; ++k)
		{
			FCanvasUVTri& X = T.AddDefaulted_GetRef();
			auto UV = [&](float G, float Radio)
			{
				// Del disco al mapa: se deshace el giro
				const FVector2D D(FMath::Cos(G) * Radio, FMath::Sin(G) * Radio);
				const FVector2D W2 = FVector2D(P) + FVector2D(D.X * Cos + D.Y * Sin, -D.X * Sin + D.Y * Cos) / K;
				return (W2 - MapaDe) / MapaLado;
			};
			const float G0 = UE_TWO_PI * k / 48, G1 = UE_TWO_PI * (k + 1) / 48;
			X.V0_Pos = C * U;
			X.V1_Pos = (C + FVector2D(FMath::Cos(G0), FMath::Sin(G0)) * R) * U;
			X.V2_Pos = (C + FVector2D(FMath::Cos(G1), FMath::Sin(G1)) * R) * U;
			X.V0_UV = UV(0, 0);
			X.V1_UV = UV(G0, R);
			X.V2_UV = UV(G1, R);
			X.V0_Color = X.V1_Color = X.V2_Color = FLinearColor::White;
		}
		FCanvasTriangleItem Item(T, TMapa->GetResource());
		Item.BlendMode = SE_BLEND_Translucent;
		Canvas->DrawItem(Item);
	}
	// El camino, recortado al disco
	for (int32 k = 0; k + 1 < M.Ruta.Num() && k < 260; ++k)
	{
		FVector2D X = A(M.Ruta[k]), Y = A(M.Ruta[k + 1]);
		const FVector2D D = Y - X, F = X - C;
		const double a = D.SizeSquared(), b = 2 * FVector2D::DotProduct(F, D), c = F.SizeSquared() - FMath::Square(R - 2.0), Dis = b * b - 4 * a * c;
		if (a < 1e-6 || Dis < 0)
		{
			continue;
		}
		const double T0 = FMath::Max(0., (-b - FMath::Sqrt(Dis)) / (2 * a)), T1 = FMath::Min(1., (-b + FMath::Sqrt(Dis)) / (2 * a));
		if (T1 > T0)
		{
			Linea(X + D * T0, X + D * T1, Ladrillo, 6);
		}
	}
	auto Pega = [&](const FVector& Donde, int32 Cual, float Tam, const FLinearColor& Color, bool bSiempre)
	{
		FVector2D X = A(FVector2D(Donde)) - C;
		const double L = X.Size();
		if (L > R - Tam)
		{
			if (!bSiempre)
			{
				return;
			}
			X *= (R - Tam * .4) / L;
		}
		Icono(Cual, C + X, Tam, Color);
	};
	const ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
	if (E && !E->EnMarcha())
	{
		for (const ALatinaSurMisiones::FTienda& T : E->LasTiendas())
		{
			Pega(T.Donde, T.bMetro ? 8 : 3, 9, T.bMetro ? Amarillo : Toldo, false);
		}
		for (const ALatinaSurMisiones::FResumen& X : E->Lista())
		{
			if (!X.bCerrada)
			{
				Pega(X.Donde, X.bSecundaria ? 2 : 1, X.bSecundaria ? 8 : 11, X.bSecundaria ? FLinearColor::FromSRGBColor(FColor(86, 156, 190)) : Amarillo, !X.bSecundaria);
			}
		}
	}
	FVector Donde;
	if (E && E->Meta(Donde))
	{
		Pega(Donde, 5, 12, Amarillo, true);
	}
	else if (M.bMarca)
	{
		Pega(M.Meta, 5, 11, Ladrillo, true);
	}
	if (const ALatinaSurPolicia* G = ALatinaSurPolicia::Del(GetWorld()); G && G->Nivel() > 0)
	{
		const bool bAzul = FMath::Fmod(GetWorld()->GetTimeSeconds(), .7) < .35;
		for (const FLatinaSurPatrulla& X : G->LasPatrullas())
		{
			if (X.Coche)
			{
				Pega(X.Coche->GetActorLocation(), 6, 8, bAzul ? FLinearColor(.1f, .3f, 1) : Crema, true);
			}
		}
		for (const ALatinaSurAgente* X : G->LosAgentes())
		{
			if (X && !X->bCaido)
			{
				Pega(X->GetActorLocation(), 6, 5, FLinearColor(.1f, .3f, 1), false);
			}
		}
	}
	const float G = Q->GetActorRotation().Yaw * UE_PI / 180 + Gira;
	const FVector2D F(FMath::Cos(G), FMath::Sin(G)), D(-F.Y, F.X);
	Poligono({C + F * 15, C + D * 10 - F * 9, C - F * 4, C - D * 10 - F * 9}, Noche);
	Poligono({C + F * 11, C + D * 7 - F * 6.5, C - F * 3, C - D * 7 - F * 6.5}, Rojo);
	// El norte
	const FVector2D N(FMath::Cos(-UE_HALF_PI + Gira), FMath::Sin(-UE_HALF_PI + Gira));
	const FVector2D En = C + N * (R + 1);
	Caja(En - FVector2D(11, 13), FVector2D(22, 25), Noche, 5);
	Escribe(TEXT("N"), En - FVector2D(0, 13), ELetra::Extra, 21, Crema, ELado::Centro, false);
}

void ALatinaSurHUD::Carteles(const ALatinaSurMando& M)
{
	if (M.QuedaCartel > 0)
	{
		const float A = FMath::Clamp(M.QuedaCartel / .6f, 0.f, 1.f);
		const float T1 = Mide(M.Cartel, ELetra::Extra, 88).X, T2 = Mide(M.SubCartel, ELetra::Semi, 33).X, Ancho = FMath::Max(T1, T2) + 110;
		const FVector2D P(0, H * .36f);
		Caja(P, FVector2D(Ancho, 176), Con(Noche, .82f * A));
		Caja(P, FVector2D(18, 176), Con(Ladrillo, A));
		Caja(FVector2D(Ancho, P.Y), FVector2D(6, 176), Con(Crema, A));
		Escribe(M.Cartel, P + FVector2D(56, 10), ELetra::Extra, 88, Con(Crema, A));
		Escribe(M.SubCartel, P + FVector2D(60, 118), ELetra::Semi, 33, Con(Amarillo, A));
	}
	if (M.QuedaAviso > 0 && !M.Aviso.IsEmpty())
	{
		const float A = FMath::Clamp(M.QuedaAviso / .4f, 0.f, 1.f);
		const float Ancho = FMath::Min(520.f, float(Mide(M.Aviso, ELetra::Semi, 27).X) + 44);
		Caja(FVector2D(40, 44), FVector2D(Ancho, Mide(M.Aviso, ELetra::Semi, 27).X > 476 ? 82 : 50), Con(Noche, .8f * A), 6);
		Caja(FVector2D(40, 44), FVector2D(7, Mide(M.Aviso, ELetra::Semi, 27).X > 476 ? 82 : 50), Con(Amarillo, A));
		Parrafo(M.Aviso, FVector2D(62, 52), 476, ELetra::Semi, 27, Con(Crema, A));
	}
	if (M.Barrido > 0)
	{
		// Tres franjas en diagonal que cruzan la pantalla
		const float T = 1 - M.Barrido;
		const FLinearColor Tintas[3] = {M.ColorBarrido, Crema, Noche};
		for (int32 k = 2; k >= 0; --k)
		{
			const float X = FMath::Lerp(-.95f, 1.35f, FMath::SmoothStep(0.f, 1.f, FMath::Clamp(T * 1.25f - k * .07f, 0.f, 1.f))) * W;
			const float L = W * (.62f - .1f * k), S = 220;
			Poligono({FVector2D(X + S, 0), FVector2D(X + S + L, 0), FVector2D(X + L - S, H), FVector2D(X - S, H)}, Tintas[k]);
		}
	}
}

void ALatinaSurHUD::Partida(ALatinaSurMando& M)
{
	APawn* Q = GetOwningPawn();
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	const ALatinaSurPersonaje* Yo = M.Persona();
	if (!Q || !P || !Yo)
	{
		return;
	}
	const float Delta = GetWorld()->GetDeltaSeconds();
	const double Ahora = GetWorld()->GetTimeSeconds();
	const ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
	const ALatinaSurPolicia* G = ALatinaSurPolicia::Del(GetWorld());
	const ALatinaSurCielo* Cielo = ALatinaSurCielo::Del(GetWorld());
	// Un golpe tiñe los bordes de rojo
	if (Yo->Vida < VidaVista - .5f)
	{
		Golpe = FMath::Min(1.f, Golpe + (VidaVista - Yo->Vida) / 35);
	}
	Golpe = FMath::Max(0.f, Golpe - Delta * 1.3f);
	VidaVista = FMath::FInterpTo(VidaVista, Yo->Vida, Delta, 9);
	AireVisto = FMath::FInterpTo(AireVisto, Yo->Aliento, Delta, 12);
	const float Rojez = FMath::Max(Golpe * .55f, Yo->Vida < 30 ? .16f + .08f * FMath::Sin(Ahora * 6) : 0);
	if (Rojez > .01f)
	{
		constexpr int32 Bandas = 22;                       // muchas y finas, para que no se vean escalones
		for (int32 k = 0; k < Bandas; ++k)
		{
			const float L = 170 * FMath::Square(1 - float(k) / Bandas);
			const FLinearColor C = Con(Rojo, Rojez / (Bandas * .8f));
			Caja(FVector2D(0, 0), FVector2D(W, L), C);
			Caja(FVector2D(0, H - L), FVector2D(W, L), C);
			Caja(FVector2D(0, L), FVector2D(L, H - 2 * L), C);
			Caja(FVector2D(W - L, L), FVector2D(L, H - 2 * L), C);
		}
	}
	// Minimapa, con la vida y el aliento a su alrededor
	const float R = 124;
	const FVector2D C(W - R - 52, H - R - 92);
	Minimapa(M, C, R);
	Arco(C, R + 15, 9, 182, 358, Con(Noche, .75f));
	Arco(C, R + 15, 9, 182, 182 + 176 * FMath::Clamp(VidaVista / 100, 0.f, 1.f), VidaVista < 30 ? Rojo : FLinearColor::FromSRGBColor(FColor(74, 158, 108)));
	Arco(C, R + 15, 9, 2, 178, Con(Noche, .75f));
	Arco(C, R + 15, 9, 178 - 176 * FMath::Clamp(AireVisto / 100, 0.f, 1.f), 178, Amarillo);
	const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	if (Red && Ahora - Situado > .4)
	{
		Situado = Ahora;
		Calle = Red->Calle(Q->GetActorLocation(), 3500);
	}
	if (!Calle.IsEmpty())
	{
		const float Tam = FMath::Min(25.f, 25.f * 300 / FMath::Max(300.0, Mide(Calle, ELetra::Semi, 25).X));
		Placa(Calle, FVector2D(FMath::Min(double(C.X), W - 26 - Mide(Calle, ELetra::Semi, Tam).X / 2 - Tam), C.Y + R + 44), Tam);
	}
	// Arriba a la derecha: hora, dinero y sirenas
	FVector2D A(W - 44, 34);
	if (Cielo)
	{
		Escribe(Cielo->Reloj(), A, ELetra::Semi, 34, Crema, ELado::Derecha);
	}
	Escribe(FString::Printf(TEXT("%d €"), P->Datos->Estados[P->Datos->Quien].Dinero), A + FVector2D(0, 40), ELetra::Extra, 44, Crema, ELado::Derecha);
	const double Hace = FPlatformTime::Seconds() - P->Cambiado;
	if (Hace < 3)
	{
		Escribe(FString::Printf(TEXT("%+d €"), P->Cambio), A + FVector2D(-Mide(FString::Printf(TEXT("%d €"), P->Datos->Estados[P->Datos->Quien].Dinero), ELetra::Extra, 44).X - 22, 48), ELetra::Semi, 33, Con(P->Cambio > 0 ? FLinearColor::FromSRGBColor(FColor(120, 206, 150)) : FLinearColor::FromSRGBColor(FColor(240, 120, 96)), FMath::Min(1.0, 3 - Hace)), ELado::Derecha);
	}
	if (G && G->Nivel() > 0)
	{
		const bool bVe = G->TeVen();
		for (int32 k = 0; k < 5; ++k)
		{
			const FVector2D X(A.X - 15 - 38 * k, 142);
			const bool bSi = k < G->Nivel(), bLuz = bSi && (bVe ? FMath::Fmod(Ahora * 2.6 + k * .5, 1.) < .5 : FMath::Fmod(Ahora * .9, 1.) < .6);
			Caja(X + FVector2D(-14, 9), FVector2D(28, 7), Con(bSi ? Crema : Noche, .9f), 2);
			TArray<FVector2D> Cupula;
			for (int32 j = 0; j <= 10; ++j)
			{
				const float B = UE_PI + UE_PI * j / 10;
				Cupula.Add(X + FVector2D(FMath::Cos(B) * 11, 9 + FMath::Sin(B) * 17));
			}
			Poligono(Cupula, bLuz ? FLinearColor(.12f, .38f, 1) : bSi ? FLinearColor(.03f, .09f, .3f) : Con(Noche, .55f));
		}
		if (!bVe)
		{
			Caja(FVector2D(A.X - 190, 168), FVector2D(190, 6), Con(Noche, .7f), 3);
			Caja(FVector2D(A.X - 190, 168), FVector2D(FMath::Max(1.f, 190 * G->Escape()), 6), FLinearColor(.35f, .6f, 1), 3);
		}
		if (G->Detencion() > .02f)
		{
			Escribe(TEXT("Te están deteniendo"), FVector2D(W / 2, H * .64f), ELetra::Extra, 38, Crema, ELado::Centro);
			Caja(FVector2D(W / 2 - 150, H * .64f + 52), FVector2D(300, 9), Con(Noche, .8f), 4);
			Caja(FVector2D(W / 2 - 150, H * .64f + 52), FVector2D(FMath::Max(1.f, 300 * FMath::Min(1.f, G->Detencion())), 9), Rojo, 4);
		}
	}
	// El arma, a la izquierda del minimapa
	const FVector2D B(C.X - R - 46, H - 118);
	if (Q == Yo)
	{
		const ULatinaSurArmas* Ar = Yo->Armas;
		if (Ar->Cual > 0 && ALatinaSurPolicia::EnColegio(Q->GetActorLocation()))
		{
			Escribe(TEXT("Aquí, el arma va guardada"), B + FVector2D(0, 46), ELetra::Semi, 27, Con(Crema, .85f), ELado::Derecha);
		}
		else if (Ar->Cual > 0)
		{
			Escribe(Ar->Arma().Nombre, B, ELetra::Semi, 27, Con(Crema, .85f), ELado::Derecha);
			const FVector2D T = Mide(FString::Printf(TEXT("  %d"), Ar->Balas[Ar->Cual]), ELetra::Semi, 32);
			Escribe(FString::Printf(TEXT("  %d"), Ar->Balas[Ar->Cual]), B + FVector2D(0, 46), ELetra::Semi, 32, Con(Crema, .75f), ELado::Derecha);
			Escribe(Ar->Recargando() ? TEXT("...") : FString::FromInt(Ar->EnCargador[Ar->Cual]), B + FVector2D(-T.X, 30), ELetra::Extra, 54, Ar->EnCargador[Ar->Cual] <= 3 ? Rojo : Crema, ELado::Derecha);
		}
		if (Ar->bApunta)
		{
			// Mira: cuatro trazos que se abren al moverse
			const FVector2D X(W / 2, H / 2);
			const float S = 7 + 10 * FMath::Clamp(float(Q->GetVelocity().Size() / 480), 0.f, 1.f) + 9 * Yo->Cuerpo()->Retroceso;
			for (const FVector2D& D : {FVector2D(1, 0), FVector2D(-1, 0), FVector2D(0, 1), FVector2D(0, -1)})
			{
				Linea(X + D * S, X + D * (S + 11), Con(Noche, .7f), 5);
				Linea(X + D * (S + 1), X + D * (S + 10), Yo->bEnemigoEnMira ? Rojo : Crema, 2.4f);
			}
			Caja(X - FVector2D(1.5, 1.5), FVector2D(3, 3), Crema);
		}
	}
	else
	{
		float V = 0, Tope = 200;
		FString Debajo = TEXT("km/h");
		if (const ALatinaSurCoche* X = Cast<ALatinaSurCoche>(Q))
		{
			V = X->KmH();
			Tope = 240;
			if (!X->EmisoraTexto.IsEmpty() && X->EmisoraVista > 0)
			{
				Escribe(X->EmisoraTexto, FVector2D(W / 2, 40), ELetra::Semi, 32, Con(Crema, FMath::Min(1.f, X->EmisoraVista)), ELado::Centro);
			}
			const float Va = FMath::Clamp(X->Vida / 1000, 0.f, 1.f);
			Arco(B - FVector2D(70, 10), 84, 5, 230, 230 + 260 * Va, Va < .3f ? Rojo : Con(Crema, .5f));
		}
		else if (const ALatinaSurBici* Y = Cast<ALatinaSurBici>(Q))
		{
			V = Y->KmH();
			Tope = Y->Ficha().bMotor ? 140 : 60;
			if (Y->EnElAire() && Y->Vuelo() > .25f)
			{
				Escribe(FString::Printf(TEXT("%.1f s en el aire"), Y->Vuelo()), FVector2D(W / 2, H * .2f), ELetra::Extra, 46, Amarillo, ELado::Centro);
			}
		}
		else if (const ALatinaSurAvion* Z = Cast<ALatinaSurAvion>(Q))
		{
			V = Z->KmH();
			Tope = 320;
			Escribe(FString::Printf(TEXT("%.0f m"), Z->Altura()), B + FVector2D(-190, -44), ELetra::Extra, 44, Crema, ELado::Derecha);
			Escribe(TEXT("sobre el suelo"), B + FVector2D(-190, 2), ELetra::Media, 21, Con(Crema, .8f), ELado::Derecha);
			Caja(B + FVector2D(-172, -80), FVector2D(9, 128), Con(Noche, .75f), 4);
			Caja(B + FVector2D(-172, -80 + 128 * (1 - Z->Gas)), FVector2D(9, FMath::Max(1.f, 128 * Z->Gas)), Amarillo, 4);
			if (Z->EnPerdida() && FMath::Fmod(Ahora, .4) < .25)
			{
				Escribe(TEXT("Pérdida: baja el morro"), FVector2D(W / 2, H * .3f), ELetra::Extra, 44, Rojo, ELado::Centro);
			}
		}
		const FVector2D X = B - FVector2D(70, 10);
		Arco(X, 72, 11, 230, 490, Con(Noche, .75f));
		Arco(X, 72, 11, 230, 230 + 260 * FMath::Clamp(V / Tope, 0.f, 1.f), Ladrillo);
		Escribe(FString::Printf(TEXT("%.0f"), V), X - FVector2D(0, 38), ELetra::Extra, 58, Crema, ELado::Centro);
		Escribe(Debajo, X + FVector2D(0, 26), ELetra::Media, 22, Con(Crema, .85f), ELado::Centro);
	}
	// Qué hay que hacer, y lo que se dicen
	float Y = H - 74;
	if (E && E->Frase())
	{
		const FLatinaSurFrase& F = *E->Frase();
		const float Ancho = FMath::Min(1050.f, W * .56f);
		const float X = FMath::Min(W / 2, C.X - R - 250 - Ancho / 2 + 120);
		const FString Dice = F.Dice;
		const int32 Lineas = FMath::CeilToInt32(Mide(Dice, ELetra::Media, 34).X / (Ancho - 20));
		const float Alto = Lineas * 40.f;
		Escribe(F.Quien, FVector2D(X, Y - Alto - 40), ELetra::Extra, 29, Amarillo, ELado::Centro);
		Parrafo(Dice, FVector2D(X, Y - Alto), Ancho, ELetra::Media, 34, Crema, ELado::Centro);
	}
	else if (E && E->EnMarcha())
	{
		const FString T = E->Objetivo();
		const float X = FMath::Min(W / 2, C.X - R - 420);
		const FVector2D S = Mide(T, ELetra::Semi, 33);
		Caja(FVector2D(X - S.X / 2 - 22, Y - 6), FVector2D(S.X + 44, 50), Con(Noche, .72f), 6);
		Escribe(T, FVector2D(X, Y - 2), ELetra::Semi, 33, Crema, ELado::Centro);
		if (E->Queda() >= 0)
		{
			const int32 N = FMath::CeilToInt32(E->Queda());
			Escribe(FString::Printf(TEXT("%d:%02d"), N / 60, N % 60), FVector2D(W / 2, 34), ELetra::Extra, 56, N < 15 ? Rojo : Crema, ELado::Centro);
		}
		if (E->Avance() > 0 && E->Avance() < 1)
		{
			Caja(FVector2D(X - 130, Y - 24), FVector2D(260, 7), Con(Noche, .75f), 3);
			Caja(FVector2D(X - 130, Y - 24), FVector2D(FMath::Max(1.f, 260 * E->Avance()), 7), Amarillo, 3);
		}
	}
	// Lo que hace la tecla E aquí
	FString Tecla = E ? E->Consejo() : FString();
	if (Tecla.IsEmpty() && Q == Yo)
	{
		Tecla = Yo->QueHay();
	}
	if (!Tecla.IsEmpty() && !(E && E->Hablando()))
	{
		const bool bE = Tecla.RemoveFromStart(TEXT("E    "));
		const FVector2D S = Mide(Tecla, ELetra::Semi, 30);
		const float Ancho = S.X + (bE ? 82 : 40);
		const FVector2D X(W / 2 - Ancho / 2, H * .77f);
		Caja(X, FVector2D(Ancho, 50), Con(Noche, .8f), 7);
		if (bE)
		{
			Caja(X + FVector2D(9, 8), FVector2D(34, 34), Crema, 5);
			Escribe(TEXT("E"), X + FVector2D(26, 7), ELetra::Extra, 28, Noche, ELado::Centro, false);
		}
		Escribe(Tecla, X + FVector2D(bE ? 60 : 20, 6), ELetra::Semi, 30, Crema);
	}
	// Dónde queda la meta, si está a la vista
	FVector Meta;
	if (E && E->Meta(Meta))
	{
		FVector2D S;
		const FVector Ojo = M.PlayerCameraManager->GetCameraLocation();
		if (M.ProjectWorldLocationToScreen(Meta + FVector(0, 0, 170), S) && FVector::DotProduct(Meta - Ojo, M.PlayerCameraManager->GetCameraRotation().Vector()) > 0)
		{
			S /= U;
			const float L = float(FVector::Dist(Q->GetActorLocation(), Meta)) / 100;
			if (L > 14 && S.X > 40 && S.X < W - 40 && S.Y > 60 && S.Y < H - 240)
			{
				Icono(5, S, 12, Amarillo);
				Escribe(L < 1000 ? FString::Printf(TEXT("%.0f m"), L) : FString::Printf(TEXT("%.1f km"), L / 1000), S + FVector2D(0, 16), ELetra::Semi, 23, Crema, ELado::Centro);
			}
		}
	}
	if ((Ayuda -= Delta) > 0)
	{
		static const TCHAR* APie[] = {TEXT("Mayús   correr"), TEXT("Espacio   saltar y trepar"), TEXT("E   subir, entrar, hablar"), TEXT("C   cambiar de protagonista"), TEXT("M   mapa"), TEXT("T   teléfono"), TEXT("Esc   pausa"), TEXT("H   esconder esto")};
		static const TCHAR* EnCoche[] = {TEXT("W S   acelerar y frenar"), TEXT("Espacio   freno de mano"), TEXT("R   radio"), TEXT("F   claxon"), TEXT("E   bajarse"), TEXT("M   mapa"), TEXT("Esc   pausa"), TEXT("H   esconder esto")};
		static const TCHAR* EnAvion[] = {TEXT("W S   gas"), TEXT("Ratón   hacia dónde volar"), TEXT("A D   alabeo, o girar en tierra"), TEXT("Espacio   frenos"), TEXT("E   bajarse o saltar"), TEXT("M   mapa"), TEXT("Esc   pausa"), TEXT("H   esconder esto")};
		static const TCHAR* EnMoto[] = {TEXT("W S   acelerar y frenar"), TEXT("A D   tumbar"), TEXT("Mayús   dar todo el gas"), TEXT("Ratón   mirar"), TEXT("E   bajarse"), TEXT("M   mapa"), TEXT("Esc   pausa"), TEXT("H   esconder esto")};
		static const TCHAR* EnBici[] = {TEXT("W S   pedalear y frenar"), TEXT("A D   girar"), TEXT("Mayús   esprintar"), TEXT("Espacio   saltar"), TEXT("E   bajarse"), TEXT("M   mapa"), TEXT("Esc   pausa"), TEXT("H   esconder esto")};
		const TCHAR** L = Q->IsA<ALatinaSurAvion>() ? EnAvion : Q->IsA<ALatinaSurMoto>() ? EnMoto : Q->IsA<ALatinaSurBici>() ? EnBici : Q == Yo ? APie : EnCoche;
		for (int32 k = 0; k < 8; ++k)
		{
			Escribe(L[k], FVector2D(44, H - 330 + 33 * k), ELetra::Semi, 26, Con(Crema, FMath::Min(1.f, Ayuda)));
		}
	}
}

void ALatinaSurHUD::DrawHUD()
{
	Super::DrawHUD();
	ALatinaSurMando* M = Cast<ALatinaSurMando>(GetOwningPlayerController());
	if (!Canvas || !M || bOculta || !DeBase || !FSlateApplication::IsInitialized())
	{
		return;
	}
	U = Canvas->ClipY / 1080.f;
	W = Canvas->ClipX / U;
	H = 1080;
	switch (M->Pantalla)
	{
	case ELatinaSurPantalla::Juego: Partida(*M); break;
	case ELatinaSurPantalla::Inicio: Portada(*M); break;
	case ELatinaSurPantalla::Mapa: Mapa(*M); break;
	default: Menu(*M);
	}
	Carteles(*M);
}
