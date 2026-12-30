#include "Juego/LatinaSurMisiones.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "Juego/LatinaSurAgente.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurHUD.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurPartida.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"
#include "Juego/LatinaSurSonido.h"
#include "Juego/LatinaSurTrafico.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogMisiones, Log, All);

static constexpr int32 CuantosAzulejos = 12;

ALatinaSurMisiones::ALatinaSurMisiones()
{
	PrimaryActorTick.bCanEverTick = true;
	SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Raiz")));
}

ALatinaSurMisiones* ALatinaSurMisiones::Del(const UWorld* Mundo)
{
	for (TActorIterator<ALatinaSurMisiones> It(Mundo); It; ++It)
	{
		return *It;
	}
	return nullptr;
}

ALatinaSurMando* ALatinaSurMisiones::Mando() const
{
	return Cast<ALatinaSurMando>(GetWorld()->GetFirstPlayerController());
}

void ALatinaSurMisiones::BeginPlay()
{
	Super::BeginPlay();
	const FString Datos = FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos/");
	TArray<FString> Filas;
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("lugares.csv")));
	for (const FString& F : Filas)
	{
		TArray<FString> X;
		if (F.ParseIntoArray(X, TEXT(";")) >= 6)
		{
			Lugares.Add(X[0], {X[1], FVector(FCString::Atod(*X[2]), FCString::Atod(*X[3]), FCString::Atod(*X[4])), FCString::Atof(*X[5])});
		}
	}
	Filas.Reset();
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("rutas.csv")));
	for (const FString& F : Filas)
	{
		TArray<FString> X;
		F.ParseIntoArray(X, TEXT(";"));
		for (int32 k = 1; k < X.Num(); ++k)
		{
			TArray<FString> C;
			if (X[k].ParseIntoArrayWS(C) == 3)
			{
				Rutas.FindOrAdd(X[0]).Emplace(FCString::Atod(*C[0]), FCString::Atod(*C[1]), FCString::Atod(*C[2]));
			}
		}
	}
	auto Malla = [this](const TCHAR* Cual)
	{
		UStaticMeshComponent* M = NewObject<UStaticMeshComponent>(this);
		M->SetupAttachment(GetRootComponent());
		M->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Modelos/SM_%s"), Cual), nullptr, LOAD_NoWarn | LOAD_Quiet));
		M->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		M->SetCastShadow(false);
		M->SetVisibility(false);
		M->RegisterComponent();
		return M;
	};
	Marcas = {Malla(TEXT("marca")), Malla(TEXT("marca")), Malla(TEXT("aro"))};
	for (int32 k = 0; k < Historia().Num(); ++k)
	{
		Letreros.Add(Malla(Historia()[k].bSecundaria ? TEXT("letrero_b") : TEXT("letrero")));
	}
	for (int32 k = 0; k < CuantosAzulejos; ++k)
	{
		UStaticMeshComponent* M = Malla(TEXT("azulejo"));
		if (const FLugar* L = Lugares.Find(FString::Printf(TEXT("azulejo%d"), k + 1)))
		{
			M->SetWorldLocation(L->Donde + FVector(0, 0, 105));
		}
		Placas.Add(M);
	}
	auto Pon = [this](const TCHAR* Clave, const TCHAR* Nombre, TArray<FGenero> G)
	{
		if (const FLugar* L = Lugares.Find(Clave))
		{
			Tiendas.Add({Nombre, L->Donde, MoveTemp(G)});
		}
	};
	Pon(TEXT("tienda_fruta"), TEXT("Frutas Loli"), {{TEXT("Bolsa de mandarinas"), TEXT("Recupera un poco"), 3, 25, 0, 0}, {TEXT("Medio melón"), TEXT("Recupera bastante"), 5, 45, 0, 0}});
	Pon(TEXT("tienda_bar"), TEXT("Bar La Esquina de Finat"), {{TEXT("Caña y aceitunas"), TEXT("Recupera un poco"), 3, 20, 0, 0}, {TEXT("Bocata de calamares"), TEXT("Como nuevo"), 6, 70, 0, 0}, {TEXT("Menú del día"), TEXT("Primero, segundo, pan, bebida y postre"), 13, 100, 0, 0}});
	Pon(TEXT("tienda_trastero"), TEXT("El Trastero"), {{TEXT("Pistola"), TEXT("Con un cargador"), 240, 0, 1, 15}, {TEXT("Fusil"), TEXT("Con un cargador"), 620, 0, 2, 30}, {TEXT("Balas de pistola"), TEXT("Treinta"), 25, 0, 1, 30}, {TEXT("Balas de fusil"), TEXT("Sesenta"), 60, 0, 2, 60}, {TEXT("Botiquín"), TEXT("Como nuevo"), 20, 100, 0, 0}});
	// En cada boca de metro o de Cercanías se saca billete para las demás. El número es la línea; el 0, las que piden transbordo
	static const TPair<const TCHAR*, int32> Bocas[] = {{TEXT("metro_aluche"), 5}, {TEXT("metro_empalme"), 5}, {TEXT("metro_campamento"), 5}, {TEXT("metro_eugenia"), 5}, {TEXT("metro_carabanchel"), 5}, {TEXT("metro_carpetana"), 0}, {TEXT("metro_aviacion"), 0},
		{TEXT("cerca_aluche"), 1}, {TEXT("cerca_freire"), 1}, {TEXT("cerca_aguilas"), 1}};
	for (const TPair<const TCHAR*, int32>& De : Bocas)
	{
		const FLugar* L = Lugares.Find(De.Key);
		TArray<FGenero> G;
		for (const TPair<const TCHAR*, int32>& A : Bocas)
		{
			// Primero, los de la misma línea
			if (const FLugar* H = A.Key != De.Key && De.Value && A.Value == De.Value ? Lugares.Find(A.Key) : nullptr)
			{
				G.Add({H->Nombre.Replace(TEXT("Metro "), TEXT("")).Replace(TEXT("Cercanías "), TEXT("")), De.Value == 5 ? TEXT("Línea 5, directo") : TEXT("Cercanías, directo"), 2, 0, 0, 0, A.Key});
			}
		}
		for (const TPair<const TCHAR*, int32>& A : Bocas)
		{
			if (const FLugar* H = A.Key != De.Key && !(De.Value && A.Value == De.Value) && G.Num() < 8 ? Lugares.Find(A.Key) : nullptr)
			{
				G.Add({H->Nombre.Replace(TEXT("Metro "), TEXT("")), TEXT("Con transbordo"), 2, 0, 0, 0, A.Key});
			}
		}
		if (L)
		{
			Tiendas.Add({L->Nombre, L->Donde, MoveTemp(G), true});
		}
	}
	if (Tiendas.IsEmpty())
	{
		Tiendas.Add({TEXT("Tienda"), FVector(1e9), {}});
	}
	UE_LOG(LogMisiones, Display, TEXT("%d lugares, %d rutas, %d tiendas, %d encargos"), Lugares.Num(), Rutas.Num(), Tiendas.Num(), Historia().Num());
	for (const FLatinaSurMision& M : Historia())
	{
		if (!Lugares.Contains(M.Lugar))
		{
			UE_LOG(LogMisiones, Error, TEXT("El encargo %s empieza en un lugar que no esta: %s"), M.Clave, M.Lugar);
		}
		for (const FLatinaSurPaso& Q : M.Pasos)
		{
			const bool bRuta = Q.Tipo == ELatinaSurPaso::Puertas;
			if (*Q.Lugar && !(bRuta ? Rutas.Contains(Q.Lugar) : Lugares.Contains(Q.Lugar)))
			{
				UE_LOG(LogMisiones, Error, TEXT("Al encargo %s le falta %s %s"), M.Clave, bRuta ? TEXT("la ruta") : TEXT("el lugar"), Q.Lugar);
			}
		}
	}
}

bool ALatinaSurMisiones::Abierta(int32 K) const
{
	const ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	const FLatinaSurMision& M = Historia()[K];
	return P && (!*M.Antes || P->Hecha(M.Antes)) && (M.bSecundaria || !P->Hecha(M.Clave)) && Lugares.Contains(M.Lugar);
}

TArray<ALatinaSurMisiones::FResumen> ALatinaSurMisiones::Lista() const
{
	TArray<FResumen> R;
	const ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	for (int32 k = 0; k < Historia().Num(); ++k)
	{
		const FLatinaSurMision& M = Historia()[k];
		const FLugar* L = Lugares.Find(M.Lugar);
		if (!P || !L)
		{
			continue;
		}
		FResumen& X = R.AddDefaulted_GetRef();
		X.Nombre = M.Nombre;
		X.Detalle = M.Detalle;
		X.Donde = L->Donde;
		X.bSecundaria = M.bSecundaria;
		X.bHecha = P->Hecha(M.Clave);
		X.bCerrada = !Abierta(k);
		const float* Marca = P->Datos->Marcas.Find(M.Clave);
		X.Estado = X.bHecha ? (Marca ? FString::Printf(TEXT("%d:%04.1f"), int32(*Marca / 60), FMath::Fmod(*Marca, 60.f)) : TEXT("hecho")) : X.bCerrada ? TEXT("más adelante") : M.Quien >= 0 ? ULatinaSurPartida::Protagonistas()[M.Quien].Apodo : TEXT("suelto");
	}
	return R;
}

int32 ALatinaSurMisiones::Azulejos() const
{
	const ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	return P ? P->Datos->Azulejos.Num() : 0;
}

// --- Empezar y acabar -----------------------------------------------------------------------------------------------

FString ALatinaSurMisiones::Consejo() const
{
	const ALatinaSurMando* J = Mando();
	const APawn* Q = J ? J->GetPawn() : nullptr;
	if (!Q || EnMarcha())
	{
		return FString();
	}
	const ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld());
	const bool bAPie = Q->IsA<ACharacter>();
	for (int32 k = 0; k < Historia().Num(); ++k)
	{
		const FLatinaSurMision& M = Historia()[k];
		if (bAPie && Abierta(k) && FVector::Dist(Lugares[M.Lugar].Donde, Q->GetActorLocation()) < 320)
		{
			if (A && A->Nivel() > 0)
			{
				return TEXT("Despista primero a la policía");
			}
			return M.Quien >= 0 && M.Quien != ULatinaSurPartida::Dame(this)->Datos->Quien ? FString::Printf(TEXT("«%s» es cosa de %s: pulsa C para cambiar"), M.Nombre, ULatinaSurPartida::Protagonistas()[M.Quien].Apodo) : FString::Printf(TEXT("E    %s"), M.Nombre);
		}
	}
	for (const FTienda& T : Tiendas)
	{
		if (bAPie && FVector::Dist(T.Donde, Q->GetActorLocation()) < 300)
		{
			return TEXT("E    ") + T.Nombre;
		}
	}
	return FString();
}

bool ALatinaSurMisiones::Toca()
{
	ALatinaSurMando* J = Mando();
	const APawn* Q = J ? J->GetPawn() : nullptr;
	const ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld());
	if (!Q || EnMarcha() || !Q->IsA<ACharacter>() || (A && A->Nivel() > 0))
	{
		return false;
	}
	for (int32 k = 0; k < Historia().Num(); ++k)
	{
		const FLatinaSurMision& M = Historia()[k];
		if (Abierta(k) && FVector::Dist(Lugares[M.Lugar].Donde, Q->GetActorLocation()) < 320)
		{
			return M.Quien < 0 || M.Quien == ULatinaSurPartida::Dame(this)->Datos->Quien ? Empieza(k) : false;
		}
	}
	for (int32 k = 0; k < Tiendas.Num(); ++k)
	{
		if (FVector::Dist(Tiendas[k].Donde, Q->GetActorLocation()) < 300)
		{
			EnTienda = k;
			J->Abre(ELatinaSurPantalla::Tienda);
			return true;
		}
	}
	return false;
}

bool ALatinaSurMisiones::Empieza(int32 K)
{
	if (EnMarcha() || !Historia().IsValidIndex(K))
	{
		return false;
	}
	Cual = K;
	Paso = 0;
	Total = 0;
	UE_LOG(LogMisiones, Display, TEXT("Empieza %s"), Historia()[K].Clave);
	if (ALatinaSurMando* J = Mando())
	{
		J->Cartel = Historia()[K].Nombre;
		J->SubCartel = Historia()[K].bSecundaria ? TEXT("Trabajo suelto") : TEXT("Encargo");
		J->QuedaCartel = 4.5f;
		J->QuitaMarca();
	}
	ULatinaSurSonido::Suena2D(this, TEXT("encargo"), .8f);
	Entra();
	return true;
}

/** Prepara el paso: pone lo que haga falta en la calle y arranca su reloj. */
void ALatinaSurMisiones::Entra()
{
	const FLatinaSurPaso& X = Ahora();
	UE_LOG(LogMisiones, Display, TEXT("%s, paso %d: %s"), Historia()[Cual].Clave, Paso + 1, X.Objetivo);
	Lleva = Hecho = Lejos = Pegado = Aguarda = 0;
	Limite = X.Tipo == ELatinaSurPaso::Espera ? 0 : X.Tiempo;
	Puerta = 0;
	Dichos = X.Frases;
	Dicho = 0;
	QuedaFrase = 0;
	const FLugar* L = Lugares.Find(X.Lugar);
	Sitio = L ? L->Donde : FVector::ZeroVector;
	const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	switch (X.Tipo)
	{
	case ELatinaSurPaso::Monta:
		if (X.Que >= 0 && L)
		{
			// En el carril de al lado y mirando ya hacia la primera puerta, para no salir dando la vuelta a la manzana
			float S = 0;
			FVector Hacia = FVector::ZeroVector;
			const TArray<FLatinaSurPaso>& Pasos = Historia()[Cual].Pasos;
			const TArray<FVector>* R = Pasos.IsValidIndex(Paso + 1) && Pasos[Paso + 1].Tipo == ELatinaSurPaso::Puertas ? Rutas.Find(Pasos[Paso + 1].Lugar) : nullptr;
			const FVector* Primera = R ? R->FindByPredicate([&](const FVector& P) { return FVector::Dist2D(P, L->Donde) > 1500; }) : nullptr;
			if (Primera)
			{
				Hacia = (*Primera - L->Donde).GetSafeNormal2D();
			}
			const int32 C = Red ? Red->Cercano(L->Donde, 6000, &S, Primera ? &Hacia : nullptr) : INDEX_NONE;
			FVector F = FRotator(0, L->Hacia, 0).Vector(), Donde = L->Donde;
			if (C != INDEX_NONE)
			{
				Donde = Red->En(C, S, &F) + FVector(0, 0, 8);
			}
			ALatinaSurCoche* Coche = ALatinaSurCoche::Crea(GetWorld(), X.Que, Donde, F.Rotation().Yaw, true, .5f, float(X.Que == 1 ? 1 : 4));
			Suyo = Coche;
			Sitio = Donde;
			if (ALatinaSurTrafico* T = ALatinaSurTrafico::Del(GetWorld()); T && Coche)
			{
				T->Cuida(Coche);
			}
		}
		else if (X.Que == -2 && L)
		{
			FActorSpawnParameters Como;
			Como.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
			Suyo = GetWorld()->SpawnActor<ALatinaSurBici>(L->Donde + FRotator(0, L->Hacia, 0).RotateVector(FVector(130, 90, 60)), FRotator(0, L->Hacia, 0), Como);
			Sitio = Suyo ? Suyo->GetActorLocation() - FVector(0, 0, 60) : L->Donde;
		}
		else if (X.Que <= -10 && L)
		{
			Suyo = nullptr;
			for (TActorIterator<ALatinaSurAvion> It(GetWorld()); It; ++It)
			{
				if (It->EstaLibre() && It->Modelo == -10 - X.Que && FVector::Dist2D(It->GetActorLocation(), L->Donde) < 1500)
				{
					Suyo = *It;
				}
			}
			if (!Suyo)
			{
				Suyo = ALatinaSurAvion::Crea(GetWorld(), -10 - X.Que, L->Donde, L->Hacia);
			}
		}
		if (Suyo)
		{
			Puestos.AddUnique(Suyo);
		}
		break;
	case ELatinaSurPaso::Persigue:
	{
		// Sale desde delante del jugador, por el camino más corto a su destino
		const APawn* Q = Mando() ? Mando()->GetPawn() : nullptr;
		TArray<int32> Camino;
		float S = 0;
		const FVector Mira = Q ? Q->GetActorForwardVector() : FVector::ForwardVector;
		const FVector Sale = Q ? Q->GetActorLocation() + Mira * 2600 : Sitio;
		Huida.Reset();
		EnHuida = 0;
		VPresa = 0;
		if (Red && Red->Cercano(Sale, 6000, &S) != INDEX_NONE && Red->Camino(Sale, &Mira, Sitio, Camino))
		{
			Red->Traza(Camino, Sale, Sitio, Huida);
			const FVector F = Huida.Num() > 1 ? FVector(Huida[1] - Huida[0], 0).GetSafeNormal() : Mira;
			const int32 C = Red->Cercano(FVector(Huida[0], Sale.Z), 3000, &S);
			Presa = ALatinaSurCoche::Crea(GetWorld(), X.Que, C != INDEX_NONE ? Red->En(C, S) : FVector(Huida[0], Sale.Z), F.Rotation().Yaw, false, .1f, 0);
			Puestos.AddUnique(Presa);
		}
		if (!Presa)
		{
			UE_LOG(LogMisiones, Error, TEXT("No hay camino para %s"), X.Lugar);
			Falla(TEXT("Ledesma no ha aparecido"));
			return;
		}
		break;
	}
	case ELatinaSurPaso::Limpia:
		for (int32 k = 0; k < X.Que; ++k)
		{
			const float G = 360.f * k / X.Que + 35;
			FVector Donde = Sitio + FRotator(0, G, 0).Vector() * (X.Que > 3 ? 900.f + 350 * (k % 3) : 380.f);
			FHitResult Toca;
			if (GetWorld()->LineTraceSingleByChannel(Toca, Donde + FVector(0, 0, 260), Donde - FVector(0, 0, 700), ECC_Visibility))
			{
				Donde = Toca.ImpactPoint;
			}
			if (ALatinaSurAgente* A = ALatinaSurAgente::Crea(GetWorld(), Donde, (Sitio - Donde).Rotation().Yaw + 180, 1, X.Arma))
			{
				A->Aguarda = X.Que > 3 ? 3800 : 1800;
				Matones.Add(A);
				Puestos.Add(A);
			}
		}
		break;
	case ELatinaSurPaso::Despista:
		if (ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld()))
		{
			A->PonNivel(X.Que);
		}
		break;
	default:
		break;
	}
	// El camino marcado lleva hasta la meta, salvo a pie en un parque, volando o hablando
	FVector Donde;
	if (ALatinaSurMando* J = Mando())
	{
		if (Meta(Donde) && X.Va != ELatinaSurVa::Avion && X.Va != ELatinaSurVa::Bici && X.Tipo != ELatinaSurPaso::Persigue && X.Tipo != ELatinaSurPaso::Limpia && FVector::Dist(Donde, J->GetPawn() ? J->GetPawn()->GetActorLocation() : Donde) > 6000)
		{
			J->Marca(Donde);
		}
		else
		{
			J->QuitaMarca();
		}
	}
}

bool ALatinaSurMisiones::Meta(FVector& Donde) const
{
	if (!EnMarcha() || !Historia()[Cual].Pasos.IsValidIndex(Paso))
	{
		return false;
	}
	const FLatinaSurPaso& X = Ahora();
	switch (X.Tipo)
	{
	case ELatinaSurPaso::Habla:
	case ELatinaSurPaso::Despista:
		return false;
	case ELatinaSurPaso::Puertas:
	{
		const TArray<FVector>* R = Rutas.Find(X.Lugar);
		if (R && R->IsValidIndex(Puerta))
		{
			Donde = (*R)[Puerta];
			return true;
		}
		return false;
	}
	case ELatinaSurPaso::Persigue:
		Donde = Presa ? Presa->Suelo() : Sitio;
		return Presa != nullptr;
	case ELatinaSurPaso::Monta:
		Donde = Suyo ? Suyo->GetActorLocation() - FVector(0, 0, 70) : Sitio;
		return true;
	default:
		Donde = Sitio;
		return true;
	}
}

FString ALatinaSurMisiones::Objetivo() const
{
	if (!EnMarcha())
	{
		return FString();
	}
	const FLatinaSurPaso& X = Ahora();
	if (X.Tipo == ELatinaSurPaso::Puertas)
	{
		const TArray<FVector>* R = Rutas.Find(X.Lugar);
		return FString::Printf(TEXT("%s   %d/%d"), X.Objetivo, Puerta, R ? R->Num() : 0);
	}
	if (X.Tipo == ELatinaSurPaso::Limpia)
	{
		int32 N = 0;
		for (const ALatinaSurAgente* A : Matones)
		{
			N += A && !A->bCaido;
		}
		return FString::Printf(TEXT("%s   quedan %d"), X.Objetivo, N);
	}
	return X.Objetivo;
}

void ALatinaSurMisiones::Pasa()
{
	QuedaFrase = 0;
	if (Hablando())
	{
		++Dicho;
	}
}

void ALatinaSurMisiones::Salta()
{
	if (EnMarcha())
	{
		for (ALatinaSurAgente* A : Matones)
		{
			if (A)
			{
				A->TakeDamage(1000, FDamageEvent(), nullptr, nullptr);
			}
		}
		if (Ahora().Tipo == ELatinaSurPaso::Despista)
		{
			if (ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld()))
			{
				A->Olvida();
			}
		}
		Sigue();
	}
}

void ALatinaSurMisiones::Sigue()
{
	Matones.Reset();
	Presa = nullptr;
	if (++Paso >= Historia()[Cual].Pasos.Num())
	{
		Acaba();
		return;
	}
	ULatinaSurSonido::Suena2D(this, TEXT("paso"), .5f);
	Entra();
}

void ALatinaSurMisiones::Acaba()
{
	const FLatinaSurMision& M = Historia()[Cual];
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	const bool bPrimera = !P->Hecha(M.Clave);
	P->Datos->Hechas.AddUnique(M.Clave);
	FString Detalle = bPrimera ? FString::Printf(TEXT("+%d €"), M.Paga) : FString::Printf(TEXT("+%d €"), M.Paga / 4);
	if (M.bSecundaria)
	{
		float& Marca = P->Datos->Marcas.FindOrAdd(M.Clave, 1e6f);
		Detalle += FString::Printf(TEXT("   ·   %d:%04.1f%s"), int32(Total / 60), FMath::Fmod(Total, 60.f), Total < Marca ? TEXT("   mejor marca") : TEXT(""));
		Marca = FMath::Min(Marca, Total);
	}
	P->Paga(bPrimera ? M.Paga : M.Paga / 4);
	UE_LOG(LogMisiones, Display, TEXT("Cumplido %s en %.0f s"), M.Clave, Total);
	if (ALatinaSurMando* J = Mando())
	{
		J->Cartel = M.Nombre;
		J->SubCartel = TEXT("Hecho   ·   ") + Detalle;
		J->QuedaCartel = 6;
		J->QuitaMarca();
		Limpia();
		P->Guarda(J->Persona());
	}
	else
	{
		Limpia();
	}
	ULatinaSurSonido::Suena2D(this, TEXT("cumplido"), .8f);
}

/** Recoge lo que ha puesto el encargo; lo que lleva el jugador se le queda. */
void ALatinaSurMisiones::Limpia()
{
	const APawn* Q = Mando() ? Mando()->GetPawn() : nullptr;
	for (AActor* A : Puestos)
	{
		if (A && A != Q)
		{
			A->SetLifeSpan(A->IsA<ALatinaSurAgente>() ? 25 : A->IsA<ALatinaSurAvion>() ? 0 : 90);
		}
	}
	Puestos.Reset();
	Matones.Reset();
	Presa = nullptr;
	Suyo = nullptr;
	Dichos.Reset();
	Dicho = 0;
	Cual = INDEX_NONE;
	Paso = 0;
	Limite = Lleva = Hecho = 0;
	for (UStaticMeshComponent* M : Marcas)
	{
		M->SetVisibility(false);
	}
}

void ALatinaSurMisiones::Falla(const FString& Porque)
{
	if (!EnMarcha())
	{
		return;
	}
	UE_LOG(LogMisiones, Display, TEXT("Fallado %s: %s"), Historia()[Cual].Clave, *Porque);
	if (ALatinaSurMando* J = Mando())
	{
		J->Cartel = TEXT("Se ha torcido");
		J->SubCartel = Porque + TEXT(". Puedes volver a intentarlo");
		J->QuedaCartel = 5;
		J->QuitaMarca();
	}
	ULatinaSurSonido::Suena2D(this, TEXT("torcido"), .7f);
	Limpia();
}

void ALatinaSurMisiones::Deja()
{
	Falla(TEXT("Lo has dejado a medias"));
}

// --- Cada momento ---------------------------------------------------------------------------------------------------

bool ALatinaSurMisiones::Vale(ELatinaSurVa Va) const
{
	const APawn* Q = Mando() ? Mando()->GetPawn() : nullptr;
	switch (Va)
	{
	case ELatinaSurVa::APie: return Q && Q->IsA<ACharacter>();
	case ELatinaSurVa::Bici: return Q && Q->IsA<ALatinaSurBici>() && !Q->IsA<ALatinaSurMoto>();
	case ELatinaSurVa::Coche: return Q && Q->IsA<ALatinaSurCoche>();
	case ELatinaSurVa::Avion: return Q && Q->IsA<ALatinaSurAvion>();
	default: return Q != nullptr;
	}
}

void ALatinaSurMisiones::PonMarca(const FVector& Donde, float Radio, bool bAire)
{
	const float Pulso = 1 + .06f * FMath::Sin(Late * 4);
	Marcas[0]->SetVisibility(!bAire);
	Marcas[2]->SetVisibility(bAire);
	if (bAire)
	{
		// El aro mira hacia donde hay que pasar
		FVector De = Mando() && Mando()->GetPawn() ? Donde - Mando()->GetPawn()->GetActorLocation() : FVector::ForwardVector;
		if (const TArray<FVector>* R = Rutas.Find(Ahora().Lugar); R && Puerta > 0 && R->IsValidIndex(Puerta))
		{
			De = (*R)[Puerta] - (*R)[Puerta - 1];
		}
		Marcas[2]->SetWorldLocationAndRotation(Donde, FRotator(0, De.Rotation().Yaw, Late * 25));
		Marcas[2]->SetWorldScale3D(FVector(Radio * .01f * Pulso));
	}
	else
	{
		Marcas[0]->SetWorldLocationAndRotation(Donde + FVector(0, 0, 4), FRotator(0, Late * 40, 0));
		Marcas[0]->SetWorldScale3D(FVector(FMath::Clamp(Radio * .004f, .5f, 3.4f) * Pulso, FMath::Clamp(Radio * .004f, .5f, 3.4f) * Pulso, 1));
	}
}

/** Ledesma, por su carril y sin prisa: frena si algo se le cruza. */
void ALatinaSurMisiones::Persigue(float Delta)
{
	const APawn* Q = Mando() ? Mando()->GetPawn() : nullptr;
	if (!Presa || !Q || Huida.Num() < 2)
	{
		return;
	}
	const FVector S = Presa->Suelo();
	const FVector2D Aqui(S);
	const float D = FVector::Dist2D(S, Q->GetActorLocation());
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurPresa), false, Presa);
	FHitResult Toca;
	const bool bTapado = GetWorld()->SweepSingleByObjectType(Toca, S + FVector(0, 0, 90) + Presa->GetActorForwardVector() * 230, S + FVector(0, 0, 90) + Presa->GetActorForwardVector() * (420 + VPresa * .7f), FQuat::Identity, FCollisionObjectQueryParams(ECC_TO_BITFIELD(ECC_Vehicle) | ECC_TO_BITFIELD(ECC_Pawn)), FCollisionShape::MakeSphere(70), Sin);
	while (EnHuida + 2 < Huida.Num() && FVector2D::Distance(Aqui, Huida[EnHuida + 1]) < 350)
	{
		++EnHuida;
	}
	const FVector2D Va = Huida[EnHuida + 1];
	const FVector2D Dir = (Va - Aqui).GetSafeNormal();
	const float Curva = FMath::Abs(FMath::FindDeltaAngleDegrees(Presa->GetActorRotation().Yaw, float(FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X)))));
	// Si te quedas atrás en un semáforo, para en doble fila un rato y luego sigue
	Aguarda = D > 12500 ? Aguarda + Delta : FMath::Max(0.f, Aguarda - Delta * 2);
	const float Quiere = bTapado ? 0 : FMath::Min(D > 12500 ? (Aguarda < 45 ? 0.f : 480.f) : D > 9000 ? 640.f : 1250.f, FMath::Lerp(1250.f, 520.f, FMath::Clamp(Curva / 50, 0.f, 1.f)));
	VPresa = FMath::FInterpConstantTo(VPresa, Quiere, Delta, bTapado ? 900 : 260);
	FVector Nuevo = S + FVector(Dir, 0) * VPresa * Delta;
	FHitResult Pie;
	Sin.AddIgnoredActor(Q);
	if (GetWorld()->LineTraceSingleByObjectType(Pie, Nuevo + FVector(0, 0, 160), Nuevo - FVector(0, 0, 300), FCollisionObjectQueryParams(ECC_WorldStatic), Sin))
	{
		Nuevo.Z = FMath::FInterpTo(S.Z, Pie.ImpactPoint.Z, Delta, 12);
	}
	const FRotator Giro = FMath::RInterpTo(Presa->GetActorRotation(), FRotator(0, FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X)), 0), Delta, 3.2f);
	Presa->Lleva(Nuevo, Giro.Quaternion(), VPresa, 0, Delta);
	Hecho = float(EnHuida) / Huida.Num();
	Lejos = D > 16000 ? Lejos + Delta : FMath::Max(0.f, Lejos - Delta);
	Pegado = D < 1100 && VPresa > 100 ? Pegado + Delta : FMath::Max(0.f, Pegado - Delta * .5f);
	if (ALatinaSurMando* J = Mando(); J && J->QuedaAviso <= 0 && (Lejos > 1 || Pegado > 1.5f))
	{
		J->Avisa(Lejos > 1 ? TEXT("Lo estás perdiendo") : TEXT("Demasiado cerca: te va a ver"), 1.5f);
	}
	if (Lejos > 12)
	{
		Falla(TEXT("Lo has perdido"));
	}
	else if (Pegado > 6)
	{
		Falla(TEXT("Te ha visto"));
	}
	else if (EnHuida + 2 >= Huida.Num() && FVector2D::Distance(Aqui, Va) < 500)
	{
		Presa->Lleva(S, Presa->GetActorQuat(), 0, 0, Delta);
		Sigue();
	}
}

void ALatinaSurMisiones::Tick(float Delta)
{
	Super::Tick(Delta);
	Late += Delta;
	ALatinaSurMando* J = Mando();
	const APawn* Q = J ? J->GetPawn() : nullptr;
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	if (!Q || !P)
	{
		return;
	}
	const FVector Aqui = Q->GetActorLocation(), Pies = Aqui - FVector(0, 0, Q->IsA<ACharacter>() ? 92 : 60);
	// Letreros de los encargos, y azulejos. Con la interfaz escondida, para las fotos, tampoco salen
	const ALatinaSurHUD* Interfaz = J->GetHUD<ALatinaSurHUD>();
	const bool bFoto = Interfaz && Interfaz->bOculta;
	for (int32 k = 0; k < Letreros.Num(); ++k)
	{
		const FLugar* L = Lugares.Find(Historia()[k].Lugar);
		const bool bVe = !bFoto && !EnMarcha() && L && Abierta(k) && FVector::DistSquared(L->Donde, Aqui) < FMath::Square(26000.0);
		Letreros[k]->SetVisibility(bVe);
		if (bVe)
		{
			Letreros[k]->SetWorldLocationAndRotation(L->Donde + FVector(0, 0, 195 + 7 * FMath::Sin(Late * 2 + k)), FRotator(0, Late * 45 + k * 40, 0));
		}
	}
	for (int32 k = 0; k < Placas.Num(); ++k)
	{
		const bool bSuyo = P->Datos->Azulejos.Contains(k);
		const FVector A = Placas[k]->GetComponentLocation();
		const double D = FVector::DistSquared(A, Aqui);
		Placas[k]->SetVisibility(!bSuyo && D < FMath::Square(9000.0) && Lugares.Contains(FString::Printf(TEXT("azulejo%d"), k + 1)));
		if (Placas[k]->IsVisible())
		{
			Placas[k]->SetWorldRotation(FRotator(0, Late * 60, 0));
			if (D < FMath::Square(150.0))
			{
				P->Datos->Azulejos.Add(k);
				P->Paga(25);
				J->Avisa(FString::Printf(TEXT("Azulejo encontrado: %d de %d"), P->Datos->Azulejos.Num(), CuantosAzulejos), 5);
				ULatinaSurSonido::Suena2D(this, TEXT("azulejo"), .8f);
			}
		}
	}
	// Las frases van pasando solas
	if (Hablando())
	{
		if (QuedaFrase <= 0)
		{
			QuedaFrase = 1.5f + FCString::Strlen(Dichos[Dicho].Dice) * .058f;
		}
		else if ((QuedaFrase -= Delta) <= 0)
		{
			++Dicho;
		}
	}
	if (!EnMarcha())
	{
		return;
	}
	const FLatinaSurPaso& X = Ahora();
	FVector Donde = Aqui;
	const bool bMeta = Meta(Donde);
	const bool bAire = X.Tipo == ELatinaSurPaso::Puertas && X.Va == ELatinaSurVa::Avion;
	if (bMeta && X.Tipo != ELatinaSurPaso::Persigue && X.Tipo != ELatinaSurPaso::Limpia)
	{
		PonMarca(Donde, X.Tipo == ELatinaSurPaso::Aterriza ? 800 : X.Radio * 100, bAire);
	}
	else
	{
		Marcas[0]->SetVisibility(false);
		Marcas[2]->SetVisibility(false);
	}
	if (X.Tipo != ELatinaSurPaso::Habla)
	{
		Lleva += Delta;
		Total += Delta;
	}
	if (Limite > 0 && Lleva > Limite)
	{
		Falla(TEXT("Se acabó el tiempo"));
		return;
	}
	if (const ALatinaSurCoche* C = Cast<ALatinaSurCoche>(Suyo); C && C->bRoto && Cast<ALatinaSurCoche>(Suyo) != Presa)
	{
		Falla(TEXT("El vehículo ha quedado para el desguace"));
		return;
	}
	const double D = FVector::Dist(Pies, Donde);
	// En coche, 12 metros como poco: en una calle ancha el GPS puede llevar por el otro lado
	const float Radio = X.Tipo == ELatinaSurPaso::Puertas && X.Va == ELatinaSurVa::Coche ? FMath::Max(X.Radio, 12.f) : X.Radio;
	const bool bCerca = bMeta && FVector::Dist2D(Pies, Donde) < Radio * 100 && FMath::Abs(Pies.Z - Donde.Z) < FMath::Max(300.f, X.Radio * 40);
	switch (X.Tipo)
	{
	case ELatinaSurPaso::Habla:
		if (!Hablando())
		{
			Sigue();
		}
		break;
	case ELatinaSurPaso::Ve:
		if (bCerca && Vale(X.Va))
		{
			Sigue();
		}
		break;
	case ELatinaSurPaso::Monta:
		if (Q == Suyo || (X.Que == -2 && Q->IsA<ALatinaSurBici>() && !Q->IsA<ALatinaSurMoto>()) || (X.Que == 0 && Q->IsA<ALatinaSurCoche>()))
		{
			Suyo = const_cast<APawn*>(Q);
			Sigue();
		}
		break;
	case ELatinaSurPaso::Puertas:
	{
		const TArray<FVector>* R = Rutas.Find(X.Lugar);
		if (bMeta && Vale(X.Va) && (bAire ? D < X.Radio * 100 * 1.15 : bCerca))
		{
			ULatinaSurSonido::Suena2D(this, TEXT("puerta"), .6f);
			++Puerta;
			Hecho = float(Puerta) / FMath::Max(1, R->Num());
			if (Puerta >= R->Num())
			{
				Sigue();
			}
			else if (X.Va == ELatinaSurVa::Coche)
			{
				J->Marca((*R)[Puerta]);
			}
		}
		break;
	}
	case ELatinaSurPaso::Persigue:
		Persigue(Delta);
		break;
	case ELatinaSurPaso::Limpia:
	{
		bool bQueda = false;
		for (const ALatinaSurAgente* A : Matones)
		{
			bQueda |= A && !A->bCaido;
		}
		if (!bQueda)
		{
			Sigue();
		}
		break;
	}
	case ELatinaSurPaso::Recoge:
		if (bCerca && Vale(ELatinaSurVa::APie))
		{
			ULatinaSurSonido::Suena2D(this, TEXT("caja"), .8f);
			if (ALatinaSurPersonaje* Yo = J->Persona(); Yo && X.Arma > 0)
			{
				Yo->Armas->Coge(X.Arma, 60);
				Yo->Armas->Saca(X.Arma);
			}
			Sigue();
		}
		break;
	case ELatinaSurPaso::Espera:
		Hecho = FMath::Clamp(Hecho + (bCerca ? Delta : -Delta) / FMath::Max(.1f, X.Tiempo), 0.f, 1.f);
		if (Hecho >= 1)
		{
			Sigue();
		}
		break;
	case ELatinaSurPaso::Despista:
		if (const ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld()); !A || A->Nivel() == 0)
		{
			Sigue();
		}
		break;
	case ELatinaSurPaso::Aterriza:
		if (const ALatinaSurAvion* A = Cast<ALatinaSurAvion>(Q); A && A->EnTierra() && A->V.Size() < 350 && Lleva > 2 && FVector::Dist2D(Aqui, Sitio) < 90000)
		{
			Sigue();
		}
		break;
	}
	if (EnMarcha() && Suyo && !IsValid(Suyo))
	{
		Falla(TEXT("Te has quedado sin vehículo"));
	}
}
