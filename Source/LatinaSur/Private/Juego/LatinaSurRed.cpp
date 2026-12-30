#include "Juego/LatinaSurRed.h"

#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogRed, Log, All);

bool ULatinaSurRed::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* Mundo = Cast<UWorld>(Outer);
	return Mundo && Mundo->IsGameWorld() && Super::ShouldCreateSubsystem(Outer);
}

void ULatinaSurRed::OnWorldBeginPlay(UWorld& Mundo)
{
	Super::OnWorldBeginPlay(Mundo);
	const FString Datos = FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos/");
	TArray<uint8> B;
	int32 N[6] = {};
	if (FFileHelper::LoadFileToArray(B, *(Datos / TEXT("red_trafico.bin"))) && B.Num() > 28 && FMemory::Memcmp(B.GetData(), "LST1", 4) == 0)
	{
		FMemory::Memcpy(N, B.GetData() + 4, sizeof(N));
		static_assert(sizeof(FLatinaSurCarril) == 48 && sizeof(FCruce) == 24 && sizeof(FLuz) == 28);
		if (B.Num() == 28 + int64(N[0]) * 48 + int64(N[1]) * 12 + (int64(N[2]) + N[3]) * 4 + int64(N[4]) * 24 + int64(N[5]) * 28)
		{
			const uint8* P = B.GetData() + 28;
			auto Lee = [&P](auto& Lista, int32 Cuantos)
			{
				Lista.SetNumUninitialized(Cuantos);
				FMemory::Memcpy(Lista.GetData(), P, Lista.GetTypeSize() * SIZE_T(Cuantos));
				P += Lista.GetTypeSize() * SIZE_T(Cuantos);
			};
			Lee(Carriles, N[0]);
			Lee(Puntos, N[1]);
			Lee(Enlaces, N[2]);
			Lee(Choques, N[3]);
			Lee(Cruces, N[4]);
			Lee(Luces, N[5]);
		}
	}
	Acumula.SetNumZeroed(Puntos.Num());
	DePunto.SetNumZeroed(Puntos.Num());
	Pega.SetNumZeroed(Carriles.Num());
	for (int32 L = 0; L < Carriles.Num(); ++L)
	{
		FLatinaSurCarril& C = Carriles[L];
		float S = 0, Cuesta = 0, Tuerce = 0, Antes = 0;
		for (int32 k = 0; k < C.Puntos; ++k)
		{
			const int32 i = C.Punto + k;
			S += k ? FVector3f::Dist2D(Puntos[i], Puntos[i - 1]) : 0;
			Acumula[i] = S;
			DePunto[i] = L;
			PorCasilla.FindOrAdd(Casilla(Puntos[i].X, Puntos[i].Y)).Add(i);
			if (k)
			{
				const FVector3f D = Puntos[i] - Puntos[i - 1];
				const float Va = FMath::Atan2(D.Y, D.X);
				Cuesta = D.Size2D() > 80 ? FMath::Max(Cuesta, FMath::Abs(D.Z) / D.Size2D()) : Cuesta;
				Tuerce += k > 1 ? FMath::Abs(FMath::FindDeltaAngleRadians(Antes, Va)) : 0;
				Antes = Va;
			}
		}
		C.Largo = S;
		Pega[L] = Cuesta > .25f ? 3 : Tuerce > 1.9f && C.Puntos > 1 && FVector3f::Dist2D(Puntos[C.Punto], Puntos[C.Punto + C.Puntos - 1]) < 900 ? 1 : 0;
	}
	MarcaPrincipal();
	TArray<FString> Filas;
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("calles.csv")));
	for (const FString& Fila : Filas)
	{
		TArray<FString> V;
		Fila.ParseIntoArray(V, TEXT(";"));
		FVector2D Antes = FVector2D::ZeroVector;
		for (int32 k = 1; k < V.Num(); ++k)
		{
			FString X, Y;
			if (V[k].Split(TEXT(" "), &X, &Y))
			{
				const FVector2D P(FCString::Atod(*X), FCString::Atod(*Y));
				if (k > 1)
				{
					TramosCalle.Add({NombresCalle.AddUnique(V[0]), Antes, P});
				}
				Antes = P;
			}
		}
	}
	UE_LOG(LogRed, Display, TEXT("Red de tráfico: %d carriles y enlaces, %d cruces con semáforo y %d calles con nombre"), Carriles.Num(), Cruces.Num(), NombresCalle.Num());
}

void ULatinaSurRed::MarcaPrincipal()
{
	const int32 N = Carriles.Num();
	Principal.SetNumZeroed(N);
	TArray<TArray<int32>> Vienen;
	Vienen.SetNum(N);
	for (int32 L = 0; L < N; ++L)
	{
		for (int32 k = Carriles[L].Sigue; k < Carriles[L].Sigue + Carriles[L].Siguen; ++k)
		{
			Vienen[Enlaces[k]].Add(L);
		}
	}
	auto Llena = [&](int32 De, bool bAtras)
	{
		TArray<uint8> Visto;
		Visto.SetNumZeroed(N);
		TArray<int32> Cola{De};
		Visto[De] = 1;
		while (Cola.Num())
		{
			const int32 L = Cola.Pop(EAllowShrinking::No);
			for (int32 O : bAtras ? TArrayView<const int32>(Vienen[L]) : TArrayView<const int32>(Enlaces.GetData() + Carriles[L].Sigue, Carriles[L].Siguen))
			{
				if (!Visto[O])
				{
					Visto[O] = 1;
					Cola.Add(O);
				}
			}
		}
		return Visto;
	};
	int32 Mejor = 0;
	for (int32 k = 0; k < 24 && Mejor < N / 2; ++k)
	{
		TArray<uint8> Va = Llena((k * 7919 + 13) % N, false);
		const TArray<uint8> Viene = Llena((k * 7919 + 13) % N, true);
		int32 Suma = 0;
		for (int32 L = 0; L < N; ++L)
		{
			Va[L] &= Viene[L];
			Suma += Va[L];
		}
		if (Suma > Mejor)
		{
			Mejor = Suma;
			Principal = MoveTemp(Va);
		}
	}
	UE_LOG(LogRed, Display, TEXT("Red principal: %d de %d carriles y enlaces"), Mejor, N);
}

FString ULatinaSurRed::Calle(const FVector& Donde, float Max) const
{
	const FVector2D P(Donde);
	double Minimo = FMath::Square(double(Max));
	int32 Cual = INDEX_NONE;
	for (const FTramoCalle& T : TramosCalle)
	{
		const double D = FVector2D::DistSquared(P, FMath::ClosestPointOnSegment2D(P, T.A, T.B));
		if (D < Minimo)
		{
			Minimo = D;
			Cual = T.Calle;
		}
	}
	return Cual == INDEX_NONE ? FString() : NombresCalle[Cual];
}

FVector ULatinaSurRed::En(int32 Carril, float S, FVector* Frente) const
{
	const FLatinaSurCarril& C = Carriles[Carril];
	const float* A = Acumula.GetData() + C.Punto;
	int32 Baja = 0, Sube = C.Puntos - 1;
	while (Sube - Baja > 1)
	{
		const int32 M = (Baja + Sube) / 2;
		(A[M] <= S ? Baja : Sube) = M;
	}
	const FVector P(Puntos[C.Punto + Baja]), Q(Puntos[C.Punto + Sube]);
	const float T = (S - A[Baja]) / FMath::Max(A[Sube] - A[Baja], 1.f);
	if (Frente)
	{
		*Frente = (Q - P).GetSafeNormal();
	}
	return FMath::Lerp(P, Q, double(FMath::Clamp(T, 0.f, 1.f)));
}

int32 ULatinaSurRed::Cercano(const FVector& Donde, float Max, float* S, const FVector* Hacia, bool bServicio, bool bPrincipal) const
{
	int32 Mejor = INDEX_NONE;
	double Minimo = FMath::Square(double(Max));
	const FIntPoint C = Casilla(Donde.X, Donde.Y);
	const int32 R = FMath::CeilToInt32(Max / Lado);
	for (int32 x = -R; x <= R; ++x)
	{
		for (int32 y = -R; y <= R; ++y)
		{
			const TArray<int32>* Lista = PorCasilla.Find(C + FIntPoint(x, y));
			for (int32 i : Lista ? *Lista : TArray<int32>())
			{
				const FLatinaSurCarril& L = Carriles[DePunto[i]];
				if (L.EsEnlace() || (!bServicio && L.EsServicio()) || (bPrincipal && !Principal[DePunto[i]]))
				{
					continue;
				}
				double D = FVector::DistSquared2D(FVector(Puntos[i]), Donde) + FMath::Square((Puntos[i].Z - Donde.Z) * 2);
				if (Hacia && D < Minimo)
				{
					const int32 k = FMath::Min(i, L.Punto + L.Puntos - 2);
					const double Va = FVector::DotProduct(FVector(Puntos[k + 1] - Puntos[k]).GetSafeNormal2D(), *Hacia);
					D += Va < .2 ? FMath::Square(1800.0) : 0;
				}
				if (D < Minimo)
				{
					Minimo = D;
					Mejor = i;
				}
			}
		}
	}
	if (Mejor == INDEX_NONE)
	{
		return INDEX_NONE;
	}
	if (S)
	{
		// Se afina entre ese punto y los de al lado
		const FLatinaSurCarril& L = Carriles[DePunto[Mejor]];
		double Queda = 1e18;
		for (int32 k = FMath::Max(Mejor - 1, L.Punto); k < FMath::Min(Mejor + 1, L.Punto + L.Puntos - 1); ++k)
		{
			const FVector A(Puntos[k]), B(Puntos[k + 1]);
			const FVector Q = FMath::ClosestPointOnSegment(Donde, A, B);
			const double D = FVector::DistSquared2D(Q, Donde);
			if (D < Queda)
			{
				Queda = D;
				*S = Acumula[k] + float(FVector::Dist2D(A, Q));
			}
		}
	}
	return DePunto[Mejor];
}

void ULatinaSurRed::Alrededor(const FVector& Donde, float Radio, TArray<int32>& Salen) const
{
	const FIntPoint C = Casilla(Donde.X, Donde.Y);
	const int32 R = FMath::CeilToInt32(Radio / Lado);
	for (int32 x = -R; x <= R; ++x)
	{
		for (int32 y = -R; y <= R; ++y)
		{
			if (const TArray<int32>* Lista = PorCasilla.Find(C + FIntPoint(x, y)))
			{
				for (int32 i : *Lista)
				{
					if (FVector2D::DistSquared(FVector2D(Puntos[i].X, Puntos[i].Y), FVector2D(Donde)) < FMath::Square(double(Radio)))
					{
						Salen.Add(i);
					}
				}
			}
		}
	}
	for (int32& i : Salen)
	{
		i = DePunto[i];
	}
}

double ULatinaSurRed::Reloj() const
{
	return GetWorld()->GetTimeSeconds();
}

ELatinaSurLuz ULatinaSurRed::Luz(int32 Cruce, int32 Grupo) const
{
	if (!Cruces.IsValidIndex(Cruce))
	{
		return ELatinaSurLuz::Verde;
	}
	const FCruce& C = Cruces[Cruce];
	const bool bDos = C.Fases > 1.5f;
	// Con dos calles: verde, ámbar y un respiro para cada una. Con una, el rojo es para los peatones
	const double T = FMath::Fmod(Reloj() + C.Desfase, bDos ? 52.0 : 44.0);
	const double Suyo = bDos && Grupo ? T - 26 : T;
	const double Verde = bDos ? 20 : 26;
	return Suyo >= 0 && Suyo < Verde ? ELatinaSurLuz::Verde : Suyo >= 0 && Suyo < Verde + 3 ? ELatinaSurLuz::Ambar : ELatinaSurLuz::Rojo;
}

bool ULatinaSurRed::PasaPeaton(const FVector& Donde, const FVector& Hacia) const
{
	for (int32 k = 0; k < Cruces.Num(); ++k)
	{
		if (FVector::DistSquared2D(FVector(Cruces[k].Centro), Donde) < FMath::Square(3800.))
		{
			// Quien cruza hacia el eje pasa por delante de los que van de través, y al revés
			const float A = FMath::Abs(FMath::FindDeltaAngleDegrees(float(Hacia.Rotation().Yaw), Cruces[k].Eje));
			const int32 Corta = A < 45 || A > 135 ? 1 : 0;
			return Luz(k, Cruces[k].Fases > 1.5f ? Corta : 0) == ELatinaSurLuz::Rojo;
		}
	}
	return true;
}

bool ULatinaSurRed::Camino(const FVector& Desde, const FVector* Rumbo, const FVector& Hasta, TArray<int32>& Salen, bool bDesdePatio) const
{
	// De una dársena o un patio que en los datos no enlaza con la calle se sale por su carril hasta el final, si ahí hay una calle a la misma altura.
	// Una sola vez: en una vía aislada de dos sentidos, del final de uno se volvería al del otro sin parar
	int32 Patio = INDEX_NONE;
	double Lejos = MAX_dbl;
	for (int32 k = 0; k < (bDesdePatio ? 0 : Rumbo ? 2 : 1); ++k)
	{
		const FVector Va = Rumbo ? *Rumbo * (k ? -1. : 1.) : FVector::ZeroVector;
		float S = 0, SK = 0;
		const int32 L = Cercano(Desde, 1400, &S, Rumbo ? &Va : nullptr);
		if (L == INDEX_NONE || Principal[L] || Carriles[L].Siguen || Carriles[L].Largo - S < 600)
		{
			continue;
		}
		const FVector Sale = En(L, Carriles[L].Largo);
		const int32 K = Cercano(Sale, 4000, &SK, nullptr, true, true);
		const double D = K != INDEX_NONE && FMath::Abs(En(K, SK).Z - Sale.Z) < 250 ? FVector::Dist2D(En(K, SK), Sale) : MAX_dbl;
		if (D < Lejos)
		{
			Lejos = D;
			Patio = L;
		}
	}
	if (Patio != INDEX_NONE)
	{
		FVector Va;
		const FVector Sale = En(Patio, Carriles[Patio].Largo, &Va);
		if (Camino(Sale, &Va, Hasta, Salen, true))
		{
			Salen.Insert(Patio, 0);
			return true;
		}
	}
	for (bool bPrincipal : {false, true})
	{
		float SA = 0, SB = 0;
		const int32 A = Cercano(Desde, 14000, &SA, Rumbo, true, bPrincipal), B = Cercano(Hasta, 14000, &SB, nullptr, true, bPrincipal);
		if (A == INDEX_NONE || B == INDEX_NONE)
		{
			continue;
		}
		// Para llegar vale cualquiera de las dos manos de la calle: si no, el GPS manda dar la vuelta a la manzana
		const FVector Llega = En(B, SB), Vuelta = (En(B, FMath::Max(0.f, SB - 100)) - En(B, SB + 100)).GetSafeNormal2D();
		float SO = 0, Tarda = MAX_flt, TardaOtra = MAX_flt;
		int32 O = Cercano(Hasta, 14000, &SO, &Vuelta, true, bPrincipal);
		// Pero no si por el otro lado se pasa tan lejos que la parada no cuenta: las de los encargos se dan por buenas a 12 metros
		const double DB = FVector::Dist2D(Llega, Hasta), DO = O != INDEX_NONE ? FVector::Dist2D(En(O, SO), Hasta) : 0;
		if (O == B || (O != INDEX_NONE && (DO > DB + 900 || (DB < 1100 && DO > 1100))))
		{
			O = INDEX_NONE;
		}
		TArray<int32> Otra;
		const bool bUna = Une(A, SA, B, SB, Salen, &Tarda), bOtra = O != INDEX_NONE && Une(A, SA, O, SO, Otra, &TardaOtra);
		if (bOtra && (!bUna || TardaOtra < Tarda - 2))
		{
			Salen = MoveTemp(Otra);
		}
		if (bUna || bOtra)
		{
			return true;
		}
	}
	return false;
}

bool ULatinaSurRed::Une(int32 A, float SA, int32 B, float SB, TArray<int32>& Salen, float* EnTotal) const
{
	Salen.Reset();
	if (A == B && SB >= SA)
	{
		Salen.Add(A);
		if (EnTotal)
		{
			*EnTotal = (SB - SA) / 1000;
		}
		return true;
	}
	struct FNodo { float F; int32 L; bool operator<(const FNodo& O) const { return F < O.F; } };
	TArray<FNodo> Cola;
	TArray<float> Coste;
	TArray<int32> De;
	Coste.Init(MAX_flt, Carriles.Num());
	De.Init(INDEX_NONE, Carriles.Num());
	const FVector Fin = En(B, SB);
	auto Falta = [&](int32 L) { return float(FVector::Dist2D(FVector(Puntos[Carriles[L].Punto + Carriles[L].Puntos - 1]), Fin)) / 1400; };
	auto Tarda = [&](int32 L, float Largo) { return Largo / FMath::Clamp(Carriles[L].Velocidad, 300.f, 1400.f) * (Carriles[L].EsServicio() ? 2.f : 1.f) + (Carriles[L].EsEnlace() ? 1.2f : 0) + Pega[L] * 60.f; };
	Coste[A] = Tarda(A, Carriles[A].Largo - SA);
	Cola.HeapPush({Coste[A] + Falta(A), A});
	bool bLlega = false;
	while (Cola.Num())
	{
		FNodo N;
		Cola.HeapPop(N, EAllowShrinking::No);
		if (N.F > Coste[N.L] + Falta(N.L) + .01f)
		{
			continue;
		}
		if (N.L == B)
		{
			bLlega = true;
			break;
		}
		const FLatinaSurCarril& C = Carriles[N.L];
		for (int32 k = C.Sigue; k < C.Sigue + C.Siguen; ++k)
		{
			const int32 O = Enlaces[k];
			const float G = Coste[N.L] + Tarda(O, O == B ? SB : Carriles[O].Largo);
			if (G < Coste[O] - .001f)
			{
				Coste[O] = G;
				De[O] = N.L;
				Cola.HeapPush({G + (O == B ? 0 : Falta(O)), O});
			}
		}
	}
	if (!bLlega)
	{
		return false;
	}
	if (EnTotal)
	{
		*EnTotal = Coste[B];
	}
	for (int32 L = B; L != INDEX_NONE && Salen.Num() < 4000; L = L == A ? INDEX_NONE : De[L])
	{
		Salen.Add(L);
	}
	Algo::Reverse(Salen);
	return true;
}

void ULatinaSurRed::Traza(const TArray<int32>& Camino, const FVector& Desde, const FVector& Hasta, TArray<FVector2D>& Salen) const
{
	Salen.Reset();
	Salen.Add(FVector2D(Desde));
	for (int32 n = 0; n < Camino.Num(); ++n)
	{
		const FLatinaSurCarril& C = Carriles[Camino[n]];
		int32 k0 = 0, k1 = C.Puntos;
		auto Junto = [&](const FVector& P)
		{
			int32 Mejor = 0;
			for (int32 k = 1; k < C.Puntos; ++k)
			{
				Mejor = FVector::DistSquared2D(FVector(Puntos[C.Punto + k]), P) < FVector::DistSquared2D(FVector(Puntos[C.Punto + Mejor]), P) ? k : Mejor;
			}
			return Mejor;
		};
		k0 = n == 0 ? Junto(Desde) : 0;
		if (n && FVector2D::Distance(Salen.Last(), FVector2D(Puntos[C.Punto].X, Puntos[C.Punto].Y)) > 600)
		{
			// Aquí los datos no enlazan (la salida de un patio): se entra en la calle hacia delante, no volviendo atrás
			FVector Va;
			En(Camino[n - 1], Carriles[Camino[n - 1]].Largo, &Va);
			const FVector2D Frente = FVector2D(Va).GetSafeNormal();
			for (; k0 < C.Puntos; ++k0)
			{
				const FVector2D D = FVector2D(Puntos[C.Punto + k0].X, Puntos[C.Punto + k0].Y) - Salen.Last();
				if (FVector2D::DotProduct(D, Frente) > .3 * D.Size())
				{
					break;
				}
			}
		}
		k1 = n == Camino.Num() - 1 ? Junto(Hasta) + 1 : C.Puntos;
		for (int32 k = k0; k < k1; k += (k + 3 < k1 ? 3 : 1))
		{
			Salen.Add(FVector2D(Puntos[C.Punto + k].X, Puntos[C.Punto + k].Y));
		}
	}
	Salen.Add(FVector2D(Hasta));
	// Sin ganchos: una calle lateral puede empezar al otro lado de la avenida, y la ruta iba hasta allí para volver casi al mismo punto
	for (int32 i = 0; i < Salen.Num(); ++i)
	{
		double S = 0;
		int32 Salta = i;
		for (int32 k = i + 1; k < Salen.Num() - 1 && S < 2600; ++k)
		{
			S += FVector2D::Distance(Salen[k], Salen[k - 1]);
			Salta = S > 500 && FVector2D::Distance(Salen[k], Salen[i]) < 260 ? k : Salta;
		}
		if (Salta > i)
		{
			Salen.RemoveAt(i + 1, Salta - i - 1);
		}
	}
}
