#include "Juego/LatinaSurTrafico.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/OverlapResult.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "HAL/IConsoleManager.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurRed.h"
#include "Kismet/GameplayStatics.h"

DEFINE_LOG_CATEGORY_STATIC(LogTrafico, Log, All);

namespace
{
	TAutoConsoleVariable<int32> CuantoTrafico(TEXT("LS.Trafico"), 38, TEXT("Vehículos que puede haber circulando a la vez alrededor del jugador"));
	constexpr float Lejos = 19000, Fuera = 23500;
}

ALatinaSurTrafico::ALatinaSurTrafico()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
	for (int32 k = 0; k < 3; ++k)
	{
		UInstancedStaticMeshComponent* L = CreateDefaultSubobject<UInstancedStaticMeshComponent>(*FString::Printf(TEXT("Lampara%d"), k));
		L->SetupAttachment(RootComponent);
		L->SetMobility(EComponentMobility::Movable);
		L->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		L->SetCastShadow(false);
		Lamparas.Add(L);
	}
}

ALatinaSurTrafico* ALatinaSurTrafico::Del(const UWorld* Mundo)
{
	static TWeakObjectPtr<ALatinaSurTrafico> Unico;
	if (!Unico.IsValid() || Unico->GetWorld() != Mundo)
	{
		Unico = nullptr;
		for (TActorIterator<ALatinaSurTrafico> It(Mundo); It; ++It)
		{
			Unico = *It;
		}
	}
	return Unico.Get();
}

void ALatinaSurTrafico::BeginPlay()
{
	Super::BeginPlay();
	Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	if (!Red || !Red->Hay())
	{
		UE_LOG(LogTrafico, Warning, TEXT("No hay red de tráfico: falta pasar Herramientas/mapa/trafico.py"));
		SetActorTickEnabled(false);
		return;
	}
	const TCHAR* Colores[] = {TEXT("roja"), TEXT("ambar"), TEXT("verde")};
	for (int32 k = 0; k < 3; ++k)
	{
		Lamparas[k]->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Modelos/SM_semaforo_luz_%s"), Colores[k])));
	}
	// Los carriles que no llevan a ninguna parte se evitan
	Muere.Init(false, Red->Carriles.Num());
	for (bool bCambia = true; bCambia;)
	{
		bCambia = false;
		for (int32 L = 0; L < Red->Carriles.Num(); ++L)
		{
			const FLatinaSurCarril& C = Red->Carriles[L];
			bool bAcaba = !Muere[L];
			for (int32 k = C.Sigue; bAcaba && k < C.Sigue + C.Siguen; ++k)
			{
				bAcaba = Muere[Red->Enlaces[k]];
			}
			if (bAcaba)
			{
				Muere[L] = bCambia = true;
			}
		}
	}
}

int32 ALatinaSurTrafico::Atascados() const
{
	int32 N = 0;
	for (const FLatinaSurMovil& M : Moviles)
	{
		N += M.Parado > 60;
	}
	return N;
}

void ALatinaSurTrafico::Olvida(ALatinaSurCoche* Cual)
{
	if (Moviles.RemoveAllSwap([Cual](const FLatinaSurMovil& M) { return M.Coche == Cual; }))
	{
		Sueltos.AddUnique(Cual);
	}
}

void ALatinaSurTrafico::Cuida(ALatinaSurCoche* Cual)
{
	if (!Moviles.ContainsByPredicate([Cual](const FLatinaSurMovil& M) { return M.Coche == Cual; }))
	{
		Sueltos.AddUnique(Cual);
	}
}

/** Punto de su camino a una distancia de su centro, hacia delante o hacia atrás. */
FVector ALatinaSurTrafico::Punto(const FLatinaSurMovil& M, float D, FVector* Frente) const
{
	int32 k = M.Va;
	float S = M.S + D;
	while (S < 0 && k > 0)
	{
		S += Red->Carriles[M.Ruta[--k]].Largo;
	}
	while (k + 1 < M.Ruta.Num() && S > Red->Carriles[M.Ruta[k]].Largo)
	{
		S -= Red->Carriles[M.Ruta[k++]].Largo;
	}
	return Red->En(M.Ruta[k], S, Frente);
}

/** Elige por dónde seguir hasta tener camino de sobra, y olvida lo que queda muy atrás. */
void ALatinaSurTrafico::Alarga(FLatinaSurMovil& M) const
{
	float Hay = -M.S;
	for (int32 k = M.Va; k < M.Ruta.Num(); ++k)
	{
		Hay += Red->Carriles[M.Ruta[k]].Largo;
	}
	const bool bBus = M.Coche && M.Coche->Ficha().Alto > 250;
	while (Hay < 9000)
	{
		const FLatinaSurCarril& C = Red->Carriles[M.Ruta.Last()];
		FVector Llega;
		Red->En(M.Ruta.Last(), C.Largo, &Llega);
		float Suma = 0;
		int32 Elige = INDEX_NONE;
		for (int32 k = C.Sigue; k < C.Sigue + C.Siguen; ++k)
		{
			const int32 O = Red->Enlaces[k];
			const FLatinaSurCarril& E = Red->Carriles[O];
			const int32 Tras = E.EsEnlace() && E.Siguen ? Red->Enlaces[E.Sigue] : O;
			FVector Sale;
			Red->En(O, E.Largo, &Sale);
			const float Recto = float(FVector::DotProduct(Llega.GetSafeNormal2D(), Sale.GetSafeNormal2D()));
			float Peso = FMath::Exp(1.3f * Recto) * (Muere[O] ? .001f : 1.f) * (Red->Carriles[Tras].EsServicio() ? .06f : 1.f) * (Recto < -.7f ? .05f : 1.f) * (Red->Pega[O] ? .02f : 1.f);
			Peso *= bBus && (Red->Carriles[Tras].Rango > 4 || Recto < -.3f) ? .02f : 1.f;
			Suma += Peso;
			if (FMath::FRand() * Suma <= Peso)
			{
				Elige = O;
			}
		}
		if (Elige == INDEX_NONE)
		{
			M.bSinSalida = true;
			break;
		}
		M.Ruta.Add(Elige);
		Hay += Red->Carriles[Elige].Largo;
	}
	float Atras = M.S;
	int32 Sobran = 0;
	for (int32 k = M.Va - 1; k >= 0; --k)
	{
		if (Atras > 1600)
		{
			Sobran = k + 1;
			break;
		}
		Atras += Red->Carriles[M.Ruta[k]].Largo;
	}
	if (Sobran)
	{
		M.Ruta.RemoveAt(0, Sobran);
		M.Va -= Sobran;
	}
}

/** Todo lo que puede haber en medio: coches, bicis, el jugador y quien cruza. */
void ALatinaSurTrafico::Junta(const FVector& Ojo)
{
	Bultos.Reset();
	auto Coche = [&](const ALatinaSurCoche* C, const FVector& V)
	{
		const FVector P = C->Suelo(), F = C->GetActorForwardVector();
		const float R = C->Ficha().Ancho / 2, L = C->Ficha().Largo / 2 - R;
		const int32 N = C->Ficha().Largo > 700 ? 5 : 3;
		for (int32 k = 0; k < N; ++k)
		{
			Bultos.Add({FVector2D(P + F * (L * (2.f * k / (N - 1) - 1))), FVector2D(V), R, float(P.Z), C, false});
		}
	};
	for (const FLatinaSurMovil& M : Moviles)
	{
		Coche(M.Coche, M.Frente * M.V);
	}
	for (const ALatinaSurCoche* C : Sueltos)
	{
		if (IsValid(C))
		{
			Coche(C, C->GetVelocity());
		}
	}
	if (const APawn* J = UGameplayStatics::GetPlayerPawn(this, 0); J && !J->IsA<ALatinaSurCoche>())
	{
		Bultos.Add({FVector2D(J->GetActorLocation()), FVector2D(J->GetVelocity()), 45, float(J->GetActorLocation().Z - (J->IsA<ACharacter>() ? 92 : 0)), J, false});
	}
	for (TActorIterator<ALatinaSurBici> It(GetWorld()); It; ++It)
	{
		if (!It->EstaLibre() && FVector::DistSquared2D(It->GetActorLocation(), Ojo) < Lejos * Lejos)
		{
			Bultos.Add({FVector2D(It->GetActorLocation()), FVector2D(It->GetActorForwardVector() * It->KmH() / .036), 55, float(It->GetActorLocation().Z), *It, false});
		}
	}
	if (const ALatinaSurGente* Gente = ALatinaSurGente::Del(GetWorld()))
	{
		Gente->EnLaCalzada([&](const FVector& P, const FVector& V) { Bultos.Add({FVector2D(P), FVector2D(V), 48, float(P.Z), Gente, false}); });
	}
}

/** Lo libre que hay delante por su camino, en cm desde el parachoques, y a qué velocidad va lo que lo tapa. */
float ALatinaSurTrafico::Hasta(const FLatinaSurMovil& M, float Mira, float& SuVelocidad) const
{
	const FVector Aqui = M.Coche->Suelo();
	const float L = M.Coche->Ficha().Largo / 2, W = M.Coche->Ficha().Ancho / 2 + 12;
	TArray<const FBulto*, TInlineAllocator<24>> Cerca2;
	for (const FBulto& B : Bultos)
	{
		const FVector2D D = B.P - FVector2D(Aqui);
		if (B.De != M.Coche && D.SizeSquared() < FMath::Square(double(Mira + L + 300)) && FMath::Abs(B.Z - Aqui.Z) < 260 && FVector2D::DotProduct(D, FVector2D(M.Frente)) > -L * .3)
		{
			Cerca2.Add(&B);
		}
	}
	if (Cerca2.IsEmpty())
	{
		return 1e6f;
	}
	FVector F;
	for (float D = L + 30; D < L + Mira; D += D < L + 1200 ? 110 : 220)
	{
		const FVector P = Punto(M, D, &F);
		for (const FBulto* B : Cerca2)
		{
			// Los que vienen de frente en una calle estrecha pasan más justos
			const bool bDeFrente = FVector2D::DotProduct(B->V, FVector2D(F)) < -60;
			const float Roza = (B->R + W) * (bDeFrente ? .74f : 1.f);
			if (FVector2D::DistSquared(FVector2D(P), B->P) < Roza * Roza)
			{
				SuVelocidad = FMath::Max(0.f, float(FVector2D::DotProduct(B->V, FVector2D(F))));
				return FMath::Max(0.f, D - L - 60);
			}
		}
	}
	return 1e6f;
}

/** Si en ese cruce le toca esperar: alguien dentro por un camino que corta el suyo, o alguien que llega antes y con preferencia. */
bool ALatinaSurTrafico::Cede(int32 Cual, int32 Enlace, int32 De, float Llega) const
{
	const FLatinaSurMovil& M = Moviles[Cual];
	const FLatinaSurCarril& E = Red->Carriles[Enlace];
	FVector Entra, Sale;
	Red->En(Enlace, 0, &Entra);
	Red->En(Enlace, E.Largo, &Sale);
	const FVector2D Frente(Entra);
	const int32 Orden = Red->Carriles[De].Rango * 10 + (FVector::DotProduct(Entra, Sale) < .85 ? 5 : 0);
	for (int32 k = E.Choque; k < E.Choque + E.Choques; ++k)
	{
		for (auto It = Pedidos.CreateConstKeyIterator(Red->Choques[k]); It; ++It)
		{
			const FPide& P = It.Value();
			if (P.Movil == Cual)
			{
				continue;
			}
			const FLatinaSurMovil& O = Moviles[P.Movil];
			if (P.bDentro)
			{
				// Quien ha salido del mismo carril va por delante: ya se le ve
				const int32 i = O.Ruta.Find(Red->Choques[k]);
				if (i <= 0 || O.Ruta[i - 1] != De)
				{
					return M.Parado < 45;
				}
				continue;
			}
			if (M.Parado > M.Paciencia || P.Llega > Llega + 2.6f || O.Parado > 3)
			{
				continue;
			}
			// La derecha manda entre iguales. En Unreal, la derecha es el producto positivo
			const double Lado = Frente.X * P.Frente.Y - Frente.Y * P.Frente.X;
			const bool bManda = P.Orden != Orden ? P.Orden < Orden : FMath::Abs(Lado) > .35 ? Lado < 0 : P.Llega < Llega;
			if (bManda)
			{
				return true;
			}
		}
	}
	// No se entra si a la salida no hay sitio
	if (E.Siguen && M.Parado < 20)
	{
		const int32 Tras = Red->Enlaces[E.Sigue];
		for (const FLatinaSurMovil& O : Moviles)
		{
			if (&O != &M && O.V < 90 && O.Ruta[O.Va] == Tras && O.S - O.Coche->Ficha().Largo / 2 < M.Coche->Ficha().Largo + 120)
			{
				return true;
			}
		}
	}
	return false;
}

void ALatinaSurTrafico::Mueve(int32 Cual, float Delta)
{
	FLatinaSurMovil& M = Moviles[Cual];
	const FLatinaSurFicha& F = M.Coche->Ficha();
	const float L = F.Largo / 2;
	const bool bBus = F.Alto > 250;
	// Lo que pide la calle: su límite, y menos en las curvas
	float Quiere = Red->Carriles[M.Ruta[M.Va]].Velocidad * M.Crucero;
	FVector Antes, Ahora;
	Punto(M, F.EjeDel, &Antes);
	const float ALado = bBus ? 130.f : 230.f;
	for (float D = 300, Paso = 300; D < 3600; D += Paso, Paso *= 1.25f)
	{
		Punto(M, F.EjeDel + D, &Ahora);
		const float Tuerce = FMath::Acos(FMath::Clamp(float(FVector::DotProduct(Antes.GetSafeNormal2D(), Ahora.GetSafeNormal2D())), -1.f, 1.f)) / Paso;
		if (Tuerce > 1e-5f)
		{
			const float Curva = FMath::Max(ALado / Tuerce, 230.f * 230.f);
			Quiere = FMath::Min(Quiere, FMath::Sqrt(Curva + 2 * 190 * FMath::Max(0.f, D - Paso)));
		}
		Antes = Ahora;
	}
	auto Acorta = [&M](float Hueco, float Suya)
	{
		const float Guarda = 170 + M.V * 1.15f + M.V * (M.V - Suya) / (2 * FMath::Sqrt(170.f * 260.f));
		return -FMath::Square(FMath::Max(Guarda, 170.f) / FMath::Max(Hueco, 25.f));
	};
	float Tira = 1 - FMath::Pow(M.V / FMath::Max(Quiere, 60.f), 4.f), Aprieta = 0;
	float Suya = 0;
	const float Hueco = Hasta(M, 900 + M.V * 2.6f, Suya);
	Aprieta = Hueco < 1e5f ? Acorta(Hueco, Suya) : 0;
	// Semáforos y cruces
	float D = Red->Carriles[M.Ruta[M.Va]].Largo - M.S;
	for (int32 k = M.Va; k + 1 < M.Ruta.Num() && D < 4200; ++k)
	{
		const FLatinaSurCarril& C = Red->Carriles[M.Ruta[k]];
		const FLatinaSurCarril& N = Red->Carriles[M.Ruta[k + 1]];
		const float Linea = D - L - 60;
		if (!C.EsEnlace() && Linea > -170)
		{
			bool bPara = false;
			if (C.Cruce >= 0)
			{
				const ELatinaSurLuz Luz = Red->Luz(C.Cruce, C.Grupo);
				bPara = Luz == ELatinaSurLuz::Rojo || (Luz == ELatinaSurLuz::Ambar && Linea > M.V * M.V / 700);
			}
			if (!bPara && N.EsEnlace() && N.Choques && Linea < 1400 + M.V * 1.2f)
			{
				bPara = Cede(Cual, M.Ruta[k + 1], M.Ruta[k], FMath::Max(Linea, 0.f) / FMath::Max(M.V, 250.f));
			}
			if (bPara)
			{
				Aprieta = FMath::Min(Aprieta, Acorta(FMath::Max(Linea + 110, 20.f), 0));
				break;
			}
		}
		D += N.Largo;
	}
	if (M.bSinSalida && D < 4200)
	{
		Aprieta = FMath::Min(Aprieta, Acorta(FMath::Max(D - L, 20.f), 0));
	}
	const float A = FMath::Clamp((bBus ? 110.f : 175.f) * (Tira + Aprieta), -750.f, 200.f);
	M.V = FMath::Max(0.f, M.V + A * Delta);
	if (M.V < 6 && A <= 0)
	{
		M.V = 0;
	}
	M.Frena = FMath::FInterpTo(M.Frena, A < -60 || M.V < 5 ? 1.f : 0.f, Delta, 9.f);
	M.Parado = M.V < 20 ? M.Parado + Delta : 0;
	M.S += M.V * Delta;
	Kilometros += M.V * Delta / 1e5;
	while (M.S > Red->Carriles[M.Ruta[M.Va]].Largo && M.Va + 1 < M.Ruta.Num())
	{
		M.S -= Red->Carriles[M.Ruta[M.Va++]].Largo;
	}
	M.S = FMath::Min(M.S, Red->Carriles[M.Ruta[M.Va]].Largo);
	Alarga(M);
	// Un eje en cada punto del camino, así la trasera corta la curva como en un coche de verdad
	FVector Rumbo;
	const FVector Del = Punto(M, F.EjeDel, &Rumbo), Tras = Punto(M, F.EjeTras);
	FVector Frente = (Del - Tras).GetSafeNormal();
	Frente = Frente.IsNearlyZero() ? M.Frente : Frente;
	M.Frente = Frente;
	const FVector Suelo = Tras + (Del - Tras) * (-F.EjeTras / (F.EjeDel - F.EjeTras));
	const float Volante = FMath::Clamp(FMath::FindDeltaAngleDegrees(float(Frente.Rotation().Yaw), float(Rumbo.Rotation().Yaw)), -35.f, 35.f);
	M.Coche->bFrenando = M.Frena > .5f;
	M.Coche->Lleva(Suelo, FRotationMatrix::MakeFromXZ(Frente, FVector::UpVector).ToQuat(), M.V, Volante, Delta);
}

bool ALatinaSurTrafico::Aparece(const FVector& Ojo, const FVector& Mira, bool bAlEmpezar)
{
	if (Cerca.IsEmpty())
	{
		return false;
	}
	for (int32 Intento = 0; Intento < 10; ++Intento)
	{
		const int32 L = Cerca[FMath::RandRange(0, Cerca.Num() - 1)];
		const FLatinaSurCarril& C = Red->Carriles[L];
		if (C.EsEnlace() || Muere[L] || C.Largo < 900 || FMath::FRand() > (C.EsServicio() ? .05f : C.Rango <= 2 ? 1.f : C.Rango <= 4 ? .75f : .4f))
		{
			continue;
		}
		const float Suerte = FMath::FRand();
		const TCHAR* Cual = Suerte < .33f ? TEXT("utilitario") : Suerte < .58f ? TEXT("berlina") : Suerte < .77f ? TEXT("todocamino") : Suerte < .87f ? TEXT("furgoneta") : Suerte < .94f ? TEXT("taxi") : Suerte < .97f && C.Rango <= 4 ? TEXT("autobus") : Suerte < .985f ? TEXT("patrulla") : TEXT("utilitario");
		const int32 Modelo = ALatinaSurCoche::Cual(Cual);
		const float Largo = ALatinaSurCoche::Fichas()[Modelo].Largo;
		if (C.Largo < Largo + 200)
		{
			continue;
		}
		const float S = FMath::FRandRange(Largo * .55f, C.Largo - Largo * .5f);
		const FVector P = Red->En(L, S);
		const FVector D = P - Ojo;
		const double Dista = D.Size2D();
		const bool bDelante = FVector::DotProduct(D.GetSafeNormal(), Mira) > .5;
		if (Dista > Lejos || Dista < (bAlEmpezar ? 1300 : bDelante ? 13000 : 6000))
		{
			continue;
		}
		if (Bultos.ContainsByPredicate([&](const FBulto& B) { return FVector2D::DistSquared(B.P, FVector2D(P)) < FMath::Square(double(Largo / 2 + B.R + 500)) && FMath::Abs(B.Z - P.Z) < 300; }))
		{
			continue;
		}
		FVector F;
		Red->En(L, S, &F);
		FLatinaSurMovil M;
		M.Coche = ALatinaSurCoche::Crea(GetWorld(), Modelo, P, F.Rotation().Yaw, false, FMath::FRandRange(.35f, .65f), float(FMath::RandRange(0, 11)));
		if (!M.Coche)
		{
			return false;
		}
		M.Ruta = {L};
		M.S = S;
		M.Crucero = FMath::FRandRange(.86f, 1.08f);
		M.V = C.Velocidad * M.Crucero * .6f;
		M.Paciencia = FMath::FRandRange(4.f, 9.f);
		M.Frente = F;
		Alarga(M);
		Moviles.Add(M);
		Bultos.Add({FVector2D(P), FVector2D::ZeroVector, Largo / 2, float(P.Z), M.Coche, false});
		return true;
	}
	return false;
}

void ALatinaSurTrafico::MiraSemaforos(const FVector& Ojo)
{
	TArray<FTransform> Sitios[3];
	uint32 Suma = 0;
	for (int32 k = 0; k < Red->Luces.Num(); ++k)
	{
		const ULatinaSurRed::FLuz& L = Red->Luces[k];
		if (FVector::DistSquared2D(FVector(L.Donde), Ojo) > FMath::Square(16000.))
		{
			continue;
		}
		const int32 Cruce = FMath::RoundToInt32(L.Cruce), Grupo = FMath::RoundToInt32(L.Grupo);
		// Las cabezas que no están en un cruce regulado parpadean en ámbar
		ELatinaSurLuz Luz = Cruce >= 0 ? Red->Luz(Cruce, Grupo) : ELatinaSurLuz::Ambar;
		int32 Color, Baja;
		if (L.Peatones > .5f)
		{
			Color = Cruce >= 0 && Luz == ELatinaSurLuz::Rojo ? 2 : 0;
			Baja = Color == 2 ? 25 : 0;
		}
		else
		{
			Color = Luz == ELatinaSurLuz::Rojo ? 0 : Luz == ELatinaSurLuz::Ambar ? 1 : 2;
			Baja = Color * 25;
			if (Cruce < 0 && FMath::Fmod(GetWorld()->GetTimeSeconds(), 1.f) > .5f)
			{
				continue;
			}
		}
		const FRotator Giro(0, L.Giro, 0);
		// El sitio es el del poste; la lente va 25,7 cm por delante (`_cabeza`, en modelos.py)
		Sitios[Color].Emplace(Giro, FVector(L.Donde) - FVector(0, 0, Baja) + Giro.Vector() * 25.3);
		Suma = HashCombineFast(Suma, uint32(k * 4 + Color));
	}
	if (Suma != Pintado)
	{
		Pintado = Suma;
		for (int32 k = 0; k < 3; ++k)
		{
			Lamparas[k]->ClearInstances();
			Lamparas[k]->AddInstances(Sitios[k], false, true);
		}
	}
}

void ALatinaSurTrafico::Tick(float Delta)
{
	Super::Tick(Delta);
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Camara || !UGameplayStatics::GetPlayerPawn(this, 0))
	{
		return;
	}
	Delta = FMath::Min(Delta, .1f);
	const FVector Ojo = Camara->GetCameraLocation(), Mira = Camara->GetCameraRotation().Vector();
	const bool bSalto = FVector::DistSquared2D(Ojo, UltimoOjo) > FMath::Square(9000.);
	if (FVector::DistSquared2D(Ojo, UltimoOjo) > FMath::Square(2500.))
	{
		UltimoOjo = Ojo;
		Cerca.Reset();
		Red->Alrededor(Ojo, Lejos, Cerca);
	}
	if ((MiraLuces -= Delta) <= 0)
	{
		MiraLuces = .2f;
		MiraSemaforos(Ojo);
	}
	const auto SeVe = [&](const FVector& P) { return FVector::DotProduct((P - Ojo).GetSafeNormal(), Mira) > .45; };
	const int32 Quiero = Cerca.IsEmpty() ? 0 : FMath::RoundToInt32(CuantoTrafico.GetValueOnGameThread() * ALatinaSurCielo::Bullicio(GetWorld()));
	for (int32 k = Moviles.Num() - 1; k >= 0; --k)
	{
		const FLatinaSurMovil& M = Moviles[k];
		if (!IsValid(M.Coche))
		{
			Moviles.RemoveAtSwap(k);
			continue;
		}
		const FVector P = M.Coche->GetActorLocation();
		const double D = FVector::Dist2D(P, Ojo);
		const bool bAtasco = M.Parado > 80 && (!SeVe(P) || D > 9000);
		if (D > Fuera || (D > 9000 && Moviles.Num() > Quiero + 2 && !SeVe(P)) || bAtasco || (M.bSinSalida && M.Parado > 2 && (!SeVe(P) || D > 9000)))
		{
			Retirados += bAtasco;
			M.Coche->Destroy();
			Moviles.RemoveAtSwap(k);
		}
	}
	const double Ahora = GetWorld()->GetTimeSeconds();
	for (int32 k = Sueltos.Num() - 1; k >= 0; --k)
	{
		ALatinaSurCoche* C = Sueltos[k];
		if (!IsValid(C))
		{
			Sueltos.RemoveAtSwap(k);
			continue;
		}
		const double D = FVector::Dist2D(C->GetActorLocation(), Ojo);
		if (!C->Conductor() && !C->bSirena && !C->Tags.Contains(TEXT("Mision")) && !SeVe(C->GetActorLocation()) && (D > 26000 || (D > 7000 && Ahora - C->Abandonado > (Sueltos.Num() > 12 ? 8 : 90))))
		{
			C->Destroy();
			Sueltos.RemoveAtSwap(k);
		}
	}
	Junta(Ojo);
	// Quién está dentro de cada cruce, o a punto
	Pedidos.Reset();
	for (int32 k = 0; k < Moviles.Num(); ++k)
	{
		const FLatinaSurMovil& M = Moviles[k];
		const float L = M.Coche->Ficha().Largo / 2;
		float D = -M.S;                             // distancia de su centro al principio del carril
		for (int32 j = M.Va; j > 0 && D > -L; )
		{
			D -= Red->Carriles[M.Ruta[--j]].Largo;
			if (Red->Carriles[M.Ruta[j]].EsEnlace())
			{
				Pedidos.Add(M.Ruta[j], {k, 0, 0, FVector2D(M.Frente), true});
			}
		}
		D = -M.S;
		for (int32 j = M.Va; j < M.Ruta.Num() && D < 3800; D += Red->Carriles[M.Ruta[j++]].Largo)
		{
			const FLatinaSurCarril& C = Red->Carriles[M.Ruta[j]];
			if (!C.EsEnlace())
			{
				continue;
			}
			const bool bDentro = D < L - 30;
			const FLatinaSurCarril* De = j > 0 ? &Red->Carriles[M.Ruta[j - 1]] : nullptr;
			if (!bDentro && De && De->Cruce >= 0 && Red->Luz(De->Cruce, De->Grupo) != ELatinaSurLuz::Verde)
			{
				break;                              // tiene el semáforo cerrado: no estorba
			}
			FVector Entra, Sale;
			Red->En(M.Ruta[j], 0, &Entra);
			Red->En(M.Ruta[j], C.Largo, &Sale);
			Pedidos.Add(M.Ruta[j], {k, FMath::Max(0.f, D - L) / FMath::Max(M.V, 250.f), (De ? De->Rango : 5) * 10 + (FVector::DotProduct(Entra, Sale) < .85 ? 5 : 0), FVector2D(Entra), bDentro});
		}
	}
	for (int32 k = 0; k < Moviles.Num(); ++k)
	{
		Mueve(k, Delta);
	}
	const bool bLlena = !bEmpezado || bSalto;
	for (int32 k = 0; k < (bLlena ? Quiero * 3 : 1) && Moviles.Num() < Quiero; ++k)
	{
		Aparece(Ojo, Mira, bLlena);
	}
	bEmpezado = true;
}

FLatinaSurHallado ALatinaSurTrafico::Busca(const FVector& Donde, float Max) const
{
	FLatinaSurHallado Sale;
	double Minimo = Max;
	auto Dista = [&](const FTransform& T, float Largo, float Ancho)
	{
		const FVector P = T.InverseTransformPositionNoScale(Donde);
		return FMath::Abs(P.Z) > 260 ? 1e9 : FVector2D(FMath::Max(0., FMath::Abs(P.X) - Largo / 2), FMath::Max(0., FMath::Abs(P.Y) - Ancho / 2)).Size();
	};
	auto Mira = [&](ALatinaSurCoche* C)
	{
		if (IsValid(C) && !C->Conductor() && !C->bRoto && C->KmH() < 14)
		{
			const double D = Dista(C->GetActorTransform(), C->Ficha().Largo, C->Ficha().Ancho);
			if (D < Minimo)
			{
				Minimo = D;
				Sale = {C, nullptr, INDEX_NONE, C->Ficha().Rotulo};
			}
		}
	};
	for (const FLatinaSurMovil& M : Moviles)
	{
		Mira(M.Coche);
	}
	for (ALatinaSurCoche* C : Sueltos)
	{
		Mira(C);
	}
	TArray<FOverlapResult> Toca;
	GetWorld()->OverlapMultiByObjectType(Toca, Donde, FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeSphere(Max));
	for (const FOverlapResult& T : Toca)
	{
		UInstancedStaticMeshComponent* F = Cast<UInstancedStaticMeshComponent>(T.GetComponent());
		const FString Nombre = F && F->GetStaticMesh() ? F->GetStaticMesh()->GetName() : FString();
		FTransform X;
		if (Nombre.StartsWith(TEXT("SM_coche_")) && F->GetInstanceTransform(T.ItemIndex, X, true))
		{
			const FLatinaSurFicha& Ficha = ALatinaSurCoche::Fichas()[ALatinaSurCoche::Cual(Nombre.RightChop(9))];
			const double D = Dista(X, Ficha.Largo, Ficha.Ancho);
			if (D < Minimo)
			{
				Minimo = D;
				Sale = {nullptr, F, T.ItemIndex, Ficha.Rotulo};
			}
		}
	}
	return Sale;
}

ALatinaSurCoche* ALatinaSurTrafico::Despierta(UInstancedStaticMeshComponent* Fila, int32 Cual, const FVector& Velocidad)
{
	const FString Nombre = Fila && Fila->GetStaticMesh() ? Fila->GetStaticMesh()->GetName() : FString();
	FTransform X;
	if (!Nombre.StartsWith(TEXT("SM_coche_")) || !Fila->GetInstanceTransform(Cual, X, true))
	{
		return nullptr;
	}
	const int32 N = Fila->NumCustomDataFloats;
	const float Tono = N > 0 ? Fila->PerInstanceSMCustomData[Cual * N] : .5f, Color = N > 1 ? Fila->PerInstanceSMCustomData[Cual * N + 1] : 1.f;
	// La copia se esconde bajo tierra: quitarla cambiaría el número de las demás
	FTransform Hondo = X;
	Hondo.AddToTranslation(FVector(0, 0, -30000));
	Fila->UpdateInstanceTransform(Cual, Hondo, true, true, true);
	ALatinaSurCoche* C = ALatinaSurCoche::Crea(GetWorld(), ALatinaSurCoche::Cual(Nombre.RightChop(9)), X.GetLocation(), X.Rotator().Yaw, false, Tono, Color);
	if (C)
	{
		C->Suelta(Velocidad);
		Sueltos.Add(C);
	}
	return C;
}
