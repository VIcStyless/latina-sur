#include "Juego/LatinaSurMando.h"

#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/AudioComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "HAL/PlatformMisc.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurHUD.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurModoJuego.h"
#include "Juego/LatinaSurPartida.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"
#include "Juego/LatinaSurSonido.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"

namespace
{
	/** Paseo aéreo por el barrio mientras se está en la portada. */
	struct FPlano { FVector A, B; FRotator RA, RB; float Dura; };
	const TArray<FPlano>& Planos()
	{
		static const TArray<FPlano> Lista = {
			{FVector(-52000, 106500, 12600), FVector(-39500, 102900, 11900), FRotator(-15, -16, 0), FRotator(-12, -6, 0), 15},
			{FVector(47500, 80500, 8700), FVector(53500, 92500, 8000), FRotator(-13, 62, 0), FRotator(-10, 74, 0), 14},
			{FVector(-150500, 139700, 8730), FVector(-151650, 140250, 8705), FRotator(1, -156, 0), FRotator(1, -132, 0), 13},
			{FVector(44319, 16708, 6714), FVector(43700, 15750, 6722), FRotator(-1, -122, 0), FRotator(-1, -125, 0), 14},
			{FVector(9300, 15900, 7060), FVector(11100, 14700, 6930), FRotator(0, -14, 0), FRotator(3, -26, 0), 14},
			{FVector(28900, 153500, 7640), FVector(28000, 153050, 7560), FRotator(-9, 188, 0), FRotator(-8, 181, 0), 12},
		};
		return Lista;
	}
}

ALatinaSurMando::ALatinaSurMando()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
	bShouldPerformFullTickWhenPaused = true;
}

void ALatinaSurMando::BeginPlay()
{
	Super::BeginPlay();
	if (ULatinaSurPartida* P = ULatinaSurPartida::Dame(this))
	{
		P->AplicaAjustes(this);
	}
	if (!ULatinaSurPartida::DePrueba())
	{
		Abre(ELatinaSurPantalla::Inicio);
	}
	else
	{
		bEmpezada = true;
		SetInputMode(FInputModeGameOnly());
	}
}

void ALatinaSurMando::EndPlay(const EEndPlayReason::Type Motivo)
{
	// Cerrar la ventana también guarda
	if (ULatinaSurPartida* P = bEmpezada ? ULatinaSurPartida::Dame(this) : nullptr; P && P->Datos)
	{
		P->Guarda(IsValid(GetPawn()) ? Persona() : nullptr);
	}
	Super::EndPlay(Motivo);
}

ALatinaSurPersonaje* ALatinaSurMando::Persona() const
{
	if (ALatinaSurPersonaje* Q = Cast<ALatinaSurPersonaje>(GetPawn()))
	{
		return Q;
	}
	for (TActorIterator<ALatinaSurPersonaje> It(GetWorld()); It; ++It)
	{
		return *It;
	}
	return nullptr;
}

// --- Menús ----------------------------------------------------------------------------------------------------------

void ALatinaSurMando::Abre(ELatinaSurPantalla Cual)
{
	if (Pantalla != Cual)
	{
		if (Cual == ELatinaSurPantalla::Inicio || Cual == ELatinaSurPantalla::Juego)
		{
			Antes.Reset();
		}
		else
		{
			Antes.Push(Pantalla);
		}
	}
	Pantalla = Cual;
	Elegida = 0;
	Abierto = FPlatformTime::Seconds();
	bArrastra = false;
	const bool bMenu = EnMenu();
	bShowMouseCursor = bMenu;
	if (bMenu)
	{
		FInputModeGameAndUI Modo;
		Modo.SetHideCursorDuringCapture(false);
		Modo.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		SetInputMode(Modo);
	}
	else
	{
		SetInputMode(FInputModeGameOnly());
	}
	// En la portada el barrio sigue vivo de fondo; en los demás menús, se para
	SetPause(bMenu && bEmpezada && Cual != ELatinaSurPantalla::Inicio);
	if (Cual == ELatinaSurPantalla::Inicio)
	{
		bEmpezada = false;
		EnPlano = 99;
		Plano = FMath::RandRange(0, Planos().Num() - 1);
		if (USoundBase* Que = Tema ? nullptr : ULatinaSurSonido::Dame(TEXT("tema")))
		{
			Tema = UGameplayStatics::SpawnSound2D(this, Que, 1, 1, 0, nullptr, false, false);
		}
	}
	if (Cual == ELatinaSurPantalla::Mapa)
	{
		if (const ALatinaSurPersonaje* P = Persona())
		{
			Centro = FVector2D(P->GetActorLocation());
		}
		Alto = 150000;
	}
	Rellena();
}

void ALatinaSurMando::Vuelve()
{
	if (Pantalla == ELatinaSurPantalla::Inicio)
	{
		return;
	}
	const ELatinaSurPantalla Cual = Antes.Num() ? Antes.Pop() : ELatinaSurPantalla::Juego;
	Pantalla = Cual;                                // para que Abre no lo vuelva a apuntar
	const TArray<ELatinaSurPantalla> Guarda = Antes;
	if (Cual == ELatinaSurPantalla::Inicio)
	{
		Elegida = 0;
		Rellena();
		return;
	}
	Abre(Cual);
	Antes = Guarda;
}

void ALatinaSurMando::Empieza()
{
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	ALatinaSurPersonaje* Q = Persona();
	if (!P || !Q)
	{
		return;
	}
	bEmpezada = true;
	if (Tema)
	{
		Tema->FadeOut(2.5f, 0);
		Tema = nullptr;
	}
	if (ALatinaSurCielo* C = ALatinaSurCielo::Del(GetWorld()))
	{
		C->Dia = P->Datos->Dia;
		C->PonHora(P->Datos->Hora);
	}
	if (ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld()))
	{
		A->Olvida();
	}
	P->Viste(Q);
	Abre(ELatinaSurPantalla::Juego);
	Lleva(P->Estado().Donde, P->Estado().Hacia);
	Barrido = 1;
	ColorBarrido = P->Protagonista().Color;
	Cartel = P->Protagonista().Nombre;
	SubCartel = P->Protagonista().Oficio;
	QuedaCartel = 5;
}

void ALatinaSurMando::Rellena()
{
	Opciones.Reset();
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	auto Pon = [this](const FString& Texto, TFunction<void()> Elige, const FString& Valor = FString(), TFunction<void(int32)> Cambia = nullptr, const FString& Detalle = FString(), bool bApagada = false)
	{
		FLatinaSurOpcion& O = Opciones.AddDefaulted_GetRef();
		O.Texto = Texto;
		O.Valor = Valor;
		O.Detalle = Detalle;
		O.Elige = MoveTemp(Elige);
		O.Cambia = MoveTemp(Cambia);
		O.bApagada = bApagada;
	};
	auto Ir = [this](ELatinaSurPantalla Cual) { return [this, Cual] { Abre(Cual); }; };
	const FString Marca = TEXT("Seguir con ");
	switch (Pantalla)
	{
	case ELatinaSurPantalla::Inicio:
		Titulo.Reset();
		if (P->HayGuardada())
		{
			Pon(TEXT("Continuar"), [this] { Empieza(); }, FString(), nullptr, Marca + P->Protagonista().Apodo);
		}
		Pon(TEXT("Nueva partida"), [this, P] { P->Aparta(); P->Nueva(); Empieza(); }, FString(), nullptr, P->HayGuardada() ? TEXT("Empieza la historia desde el principio. De la partida que tienes queda una copia") : TEXT("Empieza la historia desde el principio"));
		Pon(TEXT("Protagonistas"), Ir(ELatinaSurPantalla::Protagonistas), FString(), nullptr, TEXT("Nuria, Chispa y Anselmo"));
		Pon(TEXT("Ajustes"), Ir(ELatinaSurPantalla::Ajustes));
		Pon(TEXT("Controles"), Ir(ELatinaSurPantalla::Controles));
		Pon(TEXT("Créditos"), Ir(ELatinaSurPantalla::Creditos));
		Pon(TEXT("Salir"), [] { FPlatformMisc::RequestExit(false); });
		break;
	case ELatinaSurPantalla::Pausa:
		Titulo = TEXT("En pausa");
		Pon(TEXT("Seguir"), [this] { Abre(ELatinaSurPantalla::Juego); });
		Pon(TEXT("Mapa"), Ir(ELatinaSurPantalla::Mapa));
		Pon(TEXT("Encargos"), Ir(ELatinaSurPantalla::Misiones));
		Pon(TEXT("Protagonistas"), Ir(ELatinaSurPantalla::Protagonistas));
		Pon(TEXT("Ajustes"), Ir(ELatinaSurPantalla::Ajustes));
		Pon(TEXT("Controles"), Ir(ELatinaSurPantalla::Controles));
		Pon(TEXT("Guardar"), [this, P]
		{
			const bool bBien = P->Guarda(Persona());
			Abre(ELatinaSurPantalla::Juego);
			Avisa(bBien ? TEXT("Partida guardada") : TEXT("No se ha podido guardar la partida"));
		});
		Pon(TEXT("Salir a la portada"), [this, P] { P->Guarda(Persona()); Abre(ELatinaSurPantalla::Inicio); }, FString(), nullptr, TEXT("La partida se guarda sola"));
		break;
	case ELatinaSurPantalla::Protagonistas:
		Titulo = TEXT("Protagonistas");
		for (int32 k = 0; k < ULatinaSurPartida::Protagonistas().Num(); ++k)
		{
			const FLatinaSurProtagonista& X = ULatinaSurPartida::Protagonistas()[k];
			Pon(X.Nombre, [this, P, k]
			{
				if (!bEmpezada)
				{
					P->Datos->Quien = k;
					Vuelve();
					return;
				}
				Abre(ELatinaSurPantalla::Juego);
				Encarna(k);
			}, k == P->Datos->Quien ? TEXT("ahora") : FString::Printf(TEXT("%d años"), X.Edad), nullptr, FString::Printf(TEXT("%s\n«%s»"), X.Oficio, X.Frase));
		}
		Elegida = P->Datos->Quien;
		break;
	case ELatinaSurPantalla::Ajustes:
	{
		Titulo = TEXT("Ajustes");
		static const TCHAR* Calidades[] = {TEXT("Baja"), TEXT("Media"), TEXT("Alta"), TEXT("Épica")};
		auto Tanto = [](float V) { return FString::Printf(TEXT("%d %%"), FMath::RoundToInt32(V * 100)); };
		auto Aplica = [this, P] { P->AplicaAjustes(this); const int32 E = Elegida; Rellena(); Elegida = E; };
		Pon(TEXT("Calidad de imagen"), nullptr, Calidades[FMath::Clamp(P->Datos->Calidad, 0, 3)], [P, Aplica](int32 D) { P->Datos->Calidad = (P->Datos->Calidad + D + 4) % 4; Aplica(); });
		Pon(TEXT("Volumen"), nullptr, Tanto(P->Datos->Volumen), [P, Aplica](int32 D) { P->Datos->Volumen = FMath::Clamp(P->Datos->Volumen + D * .1f, 0.f, 1.f); Aplica(); });
		Pon(TEXT("Música y radio"), nullptr, Tanto(P->Datos->Musica), [P, Aplica](int32 D) { P->Datos->Musica = FMath::Clamp(P->Datos->Musica + D * .1f, 0.f, 1.f); Aplica(); });
		Pon(TEXT("Velocidad del ratón"), nullptr, Tanto(P->Datos->Raton), [P, Aplica](int32 D) { P->Datos->Raton = FMath::Clamp(P->Datos->Raton + D * .1f, .2f, 3.f); Aplica(); });
		Pon(TEXT("Cámara del revés"), nullptr, P->Datos->bAlReves ? TEXT("Sí") : TEXT("No"), [P, Aplica](int32) { P->Datos->bAlReves = !P->Datos->bAlReves; Aplica(); });
		if (ALatinaSurCielo* C = ALatinaSurCielo::Del(GetWorld()))
		{
			Pon(TEXT("Hora del día"), nullptr, C->Reloj(), [C, Aplica](int32 D) { C->PonHora(FMath::RoundToFloat(C->Hora) + D); Aplica(); }, TEXT("Para verlo todo de día o de noche"));
			Pon(TEXT("Tiempo"), nullptr, C->QuiereLluvia > 0 ? TEXT("Lluvia") : TEXT("Despejado"), [C, Aplica](int32) { C->QuiereLluvia = C->QuiereLluvia > 0 ? 0 : 1; Aplica(); });
		}
		break;
	}
	case ELatinaSurPantalla::Controles:
		Titulo = TEXT("Controles");
		break;
	case ELatinaSurPantalla::Creditos:
		Titulo = TEXT("Créditos");
		break;
	case ELatinaSurPantalla::Misiones:
		Titulo = TEXT("Encargos");
		if (ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld()))
		{
			for (const ALatinaSurMisiones::FResumen& R : M->Lista())
			{
				const FVector Donde = R.Donde;
				Pon(R.Nombre, [this, Donde] { this->Marca(Donde); Abre(ELatinaSurPantalla::Juego); Avisa(TEXT("Camino marcado en el mapa")); }, R.Estado, nullptr, R.Detalle, R.bCerrada);
			}
		}
		break;
	case ELatinaSurPantalla::Telefono:
		Titulo = TEXT("Teléfono");
		Pon(TEXT("Mapa"), Ir(ELatinaSurPantalla::Mapa));
		Pon(TEXT("Encargos"), Ir(ELatinaSurPantalla::Misiones));
		Pon(TEXT("Llamar a otro"), Ir(ELatinaSurPantalla::Protagonistas), FString(), nullptr, TEXT("Cambia de protagonista"));
		Pon(TEXT("Pedir un taxi"), Ir(ELatinaSurPantalla::Mapa), TEXT("6 €"), nullptr, TEXT("Elige un sitio en el mapa y pulsa Intro"));
		Pon(TEXT("Que me traigan el coche"), [this, P]
		{
			Abre(ELatinaSurPantalla::Juego);
			const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
			const ALatinaSurPersonaje* Q = Persona();
			float S = 0;
			const int32 L = Red && Q ? Red->Cercano(Q->GetActorLocation(), 9000, &S) : INDEX_NONE;
			if (L == INDEX_NONE || !P->Cobra(15))
			{
				Avisa(L == INDEX_NONE ? TEXT("Aquí no llega la grúa: acércate a una calle") : TEXT("La grúa son 15 €"));
				return;
			}
			FVector F;
			const FVector Pie = Red->En(L, S, &F);
			if (ALatinaSurCoche* C = ALatinaSurCoche::Crea(GetWorld(), ALatinaSurCoche::Cual(TEXT("utilitario")), Pie + FVector(0, 0, 12), F.Rotation().Yaw, true, .5f, 3))
			{
				C->Tags.Add(TEXT("Propio"));
				Avisa(TEXT("La grúa te ha dejado el coche en la calle de al lado"));
			}
		}, TEXT("15 €"));
		Pon(TEXT("Guardar"), [this, P] { P->Guarda(Persona()); Abre(ELatinaSurPantalla::Juego); Avisa(TEXT("Partida guardada")); });
		break;
	case ELatinaSurPantalla::Tienda:
		if (ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld()))
		{
			Titulo = M->Tienda().Nombre;
			for (const ALatinaSurMisiones::FGenero& G : M->Tienda().Generos)
			{
				Pon(G.Nombre, [this, P, G]
				{
					ALatinaSurPersonaje* Q = Persona();
					if (!Q || !P->Cobra(G.Precio))
					{
						Avisa(TEXT("No te llega el dinero"), 3);
						return;
					}
					ULatinaSurSonido::Suena2D(this, TEXT("caja"), .8f);
					const ALatinaSurMisiones* Encargos = ALatinaSurMisiones::Del(GetWorld());
					if (const ALatinaSurMisiones::FLugar* L = Encargos && !G.Destino.IsEmpty() ? Encargos->Lugar(G.Destino) : nullptr)
					{
						Abre(ELatinaSurPantalla::Juego);
						if (ALatinaSurCielo* C = ALatinaSurCielo::Del(GetWorld()))
						{
							C->PonHora(C->Hora + FVector::Dist2D(L->Donde, Q->GetActorLocation()) / 1.2e6f);       // unos 12 km por hora, con la espera
						}
						ULatinaSurSonido::Suena2D(this, TEXT("tren_aviso"), .7f);
						Lleva(L->Donde, L->Hacia, L->Nombre);
						return;
					}
					Q->Vida = FMath::Min(100.f, Q->Vida + G.Cura);
					if (G.Arma > 0)
					{
						Q->Armas->Coge(G.Arma, G.Balas);
					}
					const int32 E = Elegida;
					Rellena();
					Elegida = E;
				}, FString::Printf(TEXT("%d €"), G.Precio), nullptr, G.Detalle);
			}
		}
		break;
	default:
		Titulo.Reset();
	}
	Elegida = FMath::Clamp(Elegida, 0, FMath::Max(0, Opciones.Num() - 1));
}

void ALatinaSurMando::Mueve(int32 Pasos)
{
	if (Opciones.Num())
	{
		Elegida = (Elegida + Pasos + Opciones.Num() * 8) % Opciones.Num();
		ULatinaSurSonido::Suena2D(this, TEXT("menu"), .35f);
	}
}

bool ALatinaSurMando::Tecla(const FKey& T, bool bRepite)
{
	auto Es = [&T](std::initializer_list<FKey> L) { return Algo::Find(L, T) != nullptr; };
	if (Es({EKeys::Escape, EKeys::BackSpace, EKeys::Gamepad_FaceButton_Right}) || (Pantalla == ELatinaSurPantalla::Mapa && Es({EKeys::M, EKeys::Gamepad_Special_Left})) || (Pantalla == ELatinaSurPantalla::Telefono && T == EKeys::T)
		|| (Pantalla == ELatinaSurPantalla::Pausa && Es({EKeys::P, EKeys::Gamepad_Special_Right})))
	{
		if (!bRepite)
		{
			Vuelve();
		}
		return true;
	}
	if (Pantalla == ELatinaSurPantalla::Mapa)
	{
		if (Es({EKeys::MouseScrollUp, EKeys::Add, EKeys::Gamepad_RightTrigger}) || Es({EKeys::MouseScrollDown, EKeys::Subtract, EKeys::Gamepad_LeftTrigger}))
		{
			const bool bCerca = Es({EKeys::MouseScrollUp, EKeys::Add, EKeys::Gamepad_RightTrigger});
			// Acerca hacia donde está el ratón
			int32 W = 1, H = 1;
			GetViewportSize(W, H);
			const FVector2D Bajo = Centro + (Raton - FVector2D(W, H) / 2) * (Alto / H);
			Alto = FMath::Clamp(Alto * (bCerca ? .8 : 1.25), 25000., 520000.);
			Centro = Bajo - (Raton - FVector2D(W, H) / 2) * (Alto / H);
			return true;
		}
		const ALatinaSurModoJuego* Modo = GetWorld()->GetAuthGameMode<ALatinaSurModoJuego>();
		if (Es({EKeys::Enter, EKeys::E, EKeys::Gamepad_FaceButton_Bottom}) && Modo && Modo->Sitios.IsValidIndex(Sitio) && !bRepite)
		{
			ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
			const ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld());
			const FLatinaSurSitio S = Modo->Sitios[Sitio];
			Abre(ELatinaSurPantalla::Juego);
			if (A && A->Nivel() > 0)
			{
				Avisa(TEXT("Ningún taxi te coge mientras te buscan"));
			}
			else
			{
				P->Cobra(6);
				Lleva(S.Donde, S.Hacia, S.Nombre);
			}
			return true;
		}
		if (Es({EKeys::RightMouseButton, EKeys::Delete, EKeys::Gamepad_FaceButton_Left}))
		{
			QuitaMarca();
			return true;
		}
		return true;
	}
	if (Es({EKeys::Up, EKeys::W, EKeys::Gamepad_DPad_Up, EKeys::Gamepad_LeftStick_Up, EKeys::MouseScrollUp}))
	{
		Mueve(-1);
	}
	else if (Es({EKeys::Down, EKeys::S, EKeys::Gamepad_DPad_Down, EKeys::Gamepad_LeftStick_Down, EKeys::MouseScrollDown}))
	{
		Mueve(1);
	}
	else if (Opciones.IsValidIndex(Elegida) && !Opciones[Elegida].bApagada)
	{
		const bool bIzquierda = Es({EKeys::Left, EKeys::A, EKeys::Gamepad_DPad_Left, EKeys::Gamepad_LeftStick_Left});
		const bool bDerecha = Es({EKeys::Right, EKeys::D, EKeys::Gamepad_DPad_Right, EKeys::Gamepad_LeftStick_Right});
		const bool bElige = !bRepite && Es({EKeys::Enter, EKeys::SpaceBar, EKeys::E, EKeys::LeftMouseButton, EKeys::Gamepad_FaceButton_Bottom});
		if (T == EKeys::LeftMouseButton && !Opciones[Elegida].Caja.IsInside(Raton))
		{
			return true;
		}
		const FLatinaSurOpcion O = Opciones[Elegida];          // una copia: elegir puede rehacer la lista
		if ((bIzquierda || bDerecha || bElige) && O.Cambia)
		{
			ULatinaSurSonido::Suena2D(this, TEXT("menu"), .5f);
			O.Cambia(bIzquierda ? -1 : 1);
		}
		else if (bElige && O.Elige)
		{
			ULatinaSurSonido::Suena2D(this, TEXT("elige"), .6f);
			O.Elige();
		}
	}
	return true;
}

bool ALatinaSurMando::InputKey(const FInputKeyEventArgs& Que)
{
	const bool bBaja = Que.Event == IE_Pressed || Que.Event == IE_DoubleClick, bRepite = Que.Event == IE_Repeat;
	if (EnMenu())
	{
		if (Que.Key == EKeys::LeftMouseButton && Pantalla == ELatinaSurPantalla::Mapa)
		{
			if (bBaja)
			{
				bArrastra = true;
				Agarre = Raton;
			}
			else if (Que.Event == IE_Released && bArrastra)
			{
				bArrastra = false;
				if (FVector2D::Distance(Agarre, Raton) < 8)
				{
					int32 W = 1, H = 1;
					GetViewportSize(W, H);
					const FVector2D P = Centro + (Raton - FVector2D(W, H) / 2) * (Alto / H);
					const ALatinaSurModoJuego* Modo = GetWorld()->GetAuthGameMode<ALatinaSurModoJuego>();
					Marca(Modo && Modo->Sitios.IsValidIndex(Sitio) ? Modo->Sitios[Sitio].Donde : FVector(P, 7000));
				}
			}
			return true;
		}
		if (bBaja || bRepite)
		{
			Tecla(Que.Key, bRepite);
		}
		return true;
	}
	if (bBaja)
	{
		const FKey& T = Que.Key;
		const ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld());
		if (T == EKeys::Escape || T == EKeys::P || T == EKeys::Gamepad_Special_Right)
		{
			Abre(ELatinaSurPantalla::Pausa);
			return true;
		}
		if (T == EKeys::M || T == EKeys::Gamepad_Special_Left)
		{
			Abre(ELatinaSurPantalla::Mapa);
			return true;
		}
		if (T == EKeys::T || T == EKeys::Gamepad_DPad_Up)
		{
			Abre(ELatinaSurPantalla::Telefono);
			return true;
		}
		if (T == EKeys::C || T == EKeys::Gamepad_DPad_Down)
		{
			Encarna((ULatinaSurPartida::Dame(this)->Datos->Quien + 1) % ULatinaSurPartida::Protagonistas().Num());
			return true;
		}
		if ((T == EKeys::Enter || T == EKeys::Gamepad_FaceButton_Bottom) && M && M->Hablando())
		{
			ALatinaSurMisiones::Del(GetWorld())->Pasa();
			return T == EKeys::Enter;
		}
	}
	return Super::InputKey(Que);
}

// --- La partida -----------------------------------------------------------------------------------------------------

void ALatinaSurMando::Lleva(const FVector& Pies, float Hacia, const FString& Texto)
{
	if (ALatinaSurCoche* C = Cast<ALatinaSurCoche>(GetPawn()))
	{
		C->Baja(true);
	}
	else if (ALatinaSurBici* B = Cast<ALatinaSurBici>(GetPawn()))
	{
		B->Baja(true);
	}
	else if (ALatinaSurAvion* V = Cast<ALatinaSurAvion>(GetPawn()))
	{
		V->Baja(true);
	}
	ALatinaSurPersonaje* Q = Cast<ALatinaSurPersonaje>(GetPawn());
	if (!Q)
	{
		return;
	}
	Q->GetCharacterMovement()->StopMovementImmediately();
	const FVector Donde = Pies + FVector(0, 0, Q->GetSimpleCollisionHalfHeight() + 6);
	if (!Q->TeleportTo(Donde, FRotator(0, Hacia, 0)))
	{
		Q->TeleportTo(Donde, FRotator(0, Hacia, 0), false, true);
	}
	SetControlRotation(FRotator(-6, Hacia, 0));
	SetViewTarget(Q);
	PlayerCameraManager->StartCameraFade(1, 0, .9f, FLinearColor::Black, true);
	if (!Texto.IsEmpty())
	{
		Avisa(Texto);
	}
}

bool ALatinaSurMando::Encarna(int32 Quien)
{
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	const ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld());
	const ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld());
	ALatinaSurPersonaje* Q = Persona();
	if (!P || !Q || !ULatinaSurPartida::Protagonistas().IsValidIndex(Quien) || Quien == P->Datos->Quien)
	{
		return false;
	}
	if (A && A->Nivel() > 0)
	{
		Avisa(TEXT("Ahora no: te están buscando"), 3);
		return false;
	}
	if (M && M->EnMarcha())
	{
		Avisa(TEXT("Acaba antes el encargo, o déjalo desde el menú de pausa"), 3);
		return false;
	}
	if (Q == GetPawn())
	{
		P->Apunta(Q);
	}
	P->Datos->Quien = Quien;
	const FLatinaSurProtagonista& X = P->Protagonista();
	Lleva(P->Estado().Donde, P->Estado().Hacia);
	P->Viste(Q);
	Barrido = 1;
	ColorBarrido = X.Color;
	Cartel = X.Nombre;
	SubCartel = X.Oficio;
	QuedaCartel = 4.5f;
	ULatinaSurSonido::Suena2D(this, TEXT("cambio"), .7f);
	return true;
}

void ALatinaSurMando::Detenido()
{
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	ALatinaSurPersonaje* Q = Persona();
	if (!P || !Q)
	{
		return;
	}
	const int32 Multa = FMath::Min(P->Estado().Dinero, 60);
	P->Cobra(Multa);
	if (ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld()))
	{
		M->Falla(TEXT("Te han detenido"));
	}
	const ALatinaSurModoJuego* Modo = GetWorld()->GetAuthGameMode<ALatinaSurModoJuego>();
	Lleva(Modo && Modo->Sitios.IsValidIndex(6) ? Modo->Sitios[6].Donde : P->Protagonista().Casa, 156);
	for (int32 k = 1; k < ULatinaSurArmas::Todas().Num(); ++k)
	{
		Q->Armas->bSuya[k] = false;
		Q->Armas->Balas[k] = Q->Armas->EnCargador[k] = 0;
	}
	Q->Armas->Saca(0);
	Cartel = TEXT("A comisaría");
	SubCartel = FString::Printf(TEXT("Pagas %d € de multa y te quitan las armas"), Multa);
	QuedaCartel = 6;
}

void ALatinaSurMando::Multado()
{
	if (ULatinaSurPartida* P = ULatinaSurPartida::Dame(this))
	{
		const int32 Multa = FMath::Min(P->Estado().Dinero, 20);
		P->Cobra(Multa);
		Avisa(Multa > 0 ? FString::Printf(TEXT("Multa por conducir así: %d €"), Multa) : FString(TEXT("Esta vez te libras de la multa. Conduce con cuidado")));
	}
}

void ALatinaSurMando::Herido()
{
	ULatinaSurPartida* P = ULatinaSurPartida::Dame(this);
	ALatinaSurPersonaje* Q = Persona();
	if (!P || !Q)
	{
		return;
	}
	const int32 Cura = FMath::Min(P->Estado().Dinero, 40);
	P->Cobra(Cura);
	if (ALatinaSurPolicia* A = ALatinaSurPolicia::Del(GetWorld()))
	{
		A->Olvida();
	}
	if (ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld()))
	{
		M->Falla(TEXT("Te han dejado fuera de combate"));
	}
	Lleva(P->Protagonista().Casa, P->Protagonista().Hacia);
	Q->Levanta();
	Cartel = TEXT("Al ambulatorio");
	SubCartel = FString::Printf(TEXT("Unos puntos y a casa: %d €"), Cura);
	QuedaCartel = 6;
}

void ALatinaSurMando::Avisa(const FString& Texto, float Segundos)
{
	Aviso = Texto;
	QuedaAviso = Segundos;
}

void ALatinaSurMando::Marca(const FVector& Donde)
{
	Meta = Donde;
	bMarca = true;
	Recalcula = 0;
}

/** La cámara de la portada: planos lentos sobre el barrio, con un fundido entre uno y otro. */
void ALatinaSurMando::Paseo(float Delta)
{
	if (!Ojo)
	{
		Ojo = GetWorld()->SpawnActor<ACameraActor>();
		Ojo->GetCameraComponent()->bConstrainAspectRatio = false;
		Ojo->GetCameraComponent()->SetFieldOfView(62);
		Ojo->PrimaryActorTick.bTickEvenWhenPaused = true;
	}
	EnPlano += Delta;
	if (EnPlano > Planos()[Plano].Dura)
	{
		EnPlano = 0;
		Plano = (Plano + 1) % Planos().Num();
		PlayerCameraManager->StartCameraFade(1, 0, 1.2f, FLinearColor::Black, false);
	}
	const FPlano& X = Planos()[Plano];
	const float T = EnPlano / X.Dura;
	Ojo->SetActorLocationAndRotation(FMath::Lerp(X.A, X.B, double(T)), FMath::Lerp(X.RA, X.RB, T));
	if (GetViewTarget() != Ojo)
	{
		SetViewTarget(Ojo);
	}
}

void ALatinaSurMando::PlayerTick(float Delta)
{
	Super::PlayerTick(Delta);
	if (ULatinaSurPartida* P = bVestido || !Persona() ? nullptr : ULatinaSurPartida::Dame(this))
	{
		bVestido = true;
		P->Viste(Persona());
	}
	// Al cambiar de ventana el juego se para y deja libre la tarjeta gráfica
	if (const bool bAhora = FApp::HasFocus(); bAhora != bDelante && !ULatinaSurPartida::DePrueba())
	{
		bDelante = bAhora;
		if (!bDelante)
		{
			Tope = GEngine->GetMaxFPS();
			if (bEmpezada && Pantalla == ELatinaSurPantalla::Juego)
			{
				Abre(ELatinaSurPantalla::Pausa);
			}
		}
		if (!bDelante || Tope >= 0)
		{
			GEngine->SetMaxFPS(bDelante ? Tope : 20);
		}
	}
	QuedaAviso -= Delta;
	QuedaCartel -= Delta;
	Barrido = FMath::Max(0.f, Barrido - Delta * 1.35f);
	double X = 0, Y = 0;
	if (EnMenu() && GetMousePosition(X, Y))
	{
		const FVector2D Ahora(X, Y);
		if (Pantalla == ELatinaSurPantalla::Mapa && bArrastra)
		{
			int32 W = 1, H = 1;
			GetViewportSize(W, H);
			Centro -= (Ahora - Raton) * (Alto / H);
		}
		else if (Ahora != Raton)
		{
			for (int32 k = 0; k < Opciones.Num(); ++k)
			{
				if (Opciones[k].Caja.IsInside(Ahora) && k != Elegida)
				{
					Elegida = k;
					ULatinaSurSonido::Suena2D(this, TEXT("menu"), .35f);
				}
			}
		}
		Raton = Ahora;
	}
	if (!bEmpezada && EnMenu())
	{
		Paseo(Delta);
		if (Tema)
		{
			Tema->SetVolumeMultiplier(FMath::Max(.001f, ULatinaSurSonido::General * ULatinaSurSonido::Musica));
		}
	}
	const APawn* Q = GetPawn();
	if (!Q || EnMenu())
	{
		return;
	}
	if (ULatinaSurPartida* P = ULatinaSurPartida::Dame(this))
	{
		P->Datos->Segundos += Delta;
	}
	if (!bMarca)
	{
		return;
	}
	// El camino se acorta según se avanza, y se vuelve a calcular si uno se sale
	const FVector2D Aqui(Q->GetActorLocation());
	if (FVector2D::Distance(Aqui, FVector2D(Meta)) < 1800)
	{
		QuitaMarca();
		return;
	}
	double Lejos = 1e12;
	int32 Cerca = 0;
	for (int32 k = 0; k + 1 < FMath::Min(Ruta.Num(), 60); ++k)
	{
		const double D = FVector2D::Distance(Aqui, FMath::ClosestPointOnSegment2D(Aqui, Ruta[k], Ruta[k + 1]));
		if (D < Lejos)
		{
			Lejos = D;
			Cerca = k;
		}
	}
	if (Lejos < 3500 && Cerca > 0)
	{
		Ruta.RemoveAt(0, Cerca);
	}
	if ((Recalcula -= Delta) <= 0 && (Ruta.Num() < 2 || Lejos > 3500))
	{
		Recalcula = 1.5f;
		Ruta.Reset();
		TArray<int32> Carriles;
		const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
		const FVector Frente = Q->GetActorForwardVector();
		if (Red && Red->Camino(Q->GetActorLocation(), Q->IsA<ALatinaSurCoche>() ? &Frente : nullptr, Meta, Carriles))
		{
			Red->Traza(Carriles, Q->GetActorLocation(), Meta, Ruta);
		}
		else
		{
			Ruta = {Aqui, FVector2D(Meta)};
		}
	}
}
