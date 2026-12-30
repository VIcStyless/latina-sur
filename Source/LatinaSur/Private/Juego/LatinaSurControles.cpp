#include "Juego/LatinaSurControles.h"

#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "GameFramework/PlayerController.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Juego/LatinaSurHUD.h"

ULatinaSurControles* ULatinaSurControles::Dame()
{
	static TStrongObjectPtr<ULatinaSurControles> Unicos;
	if (!Unicos.IsValid())
	{
		Unicos.Reset(NewObject<ULatinaSurControles>(GetTransientPackage()));
		Unicos->Crea();
	}
	return Unicos.Get();
}

void ULatinaSurControles::Activa(const AController* Mando) const
{
	const APlayerController* Jugador = Cast<APlayerController>(Mando);
	if (UEnhancedInputLocalPlayerSubsystem* Sistema = Jugador ? ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(Jugador->GetLocalPlayer()) : nullptr)
	{
		if (!Sistema->HasMappingContext(Contexto))
		{
			Sistema->AddMappingContext(Contexto, 0);
		}
	}
}

void ULatinaSurControles::Comunes(UEnhancedInputComponent* Entrada, APawn* Quien) const
{
	Entrada->BindActionValueLambda(Ayuda, ETriggerEvent::Started, [Quien](const FInputActionValue&)
	{
		const APlayerController* Mando = Quien->GetController<APlayerController>();
		if (ALatinaSurHUD* Avisos = Mando ? Mando->GetHUD<ALatinaSurHUD>() : nullptr)
		{
			Avisos->AlternaAyuda();
		}
	});
}

void ULatinaSurControles::Crea()
{
	Contexto = NewObject<UInputMappingContext>(this);
	auto Accion = [this](EInputActionValueType Tipo)
	{
		UInputAction* A = NewObject<UInputAction>(this);
		A->ValueType = Tipo;
		return A;
	};
	Mover = Accion(EInputActionValueType::Axis2D);
	Mirar = Accion(EInputActionValueType::Axis2D);
	Saltar = Accion(EInputActionValueType::Boolean);
	Correr = Accion(EInputActionValueType::Boolean);
	Pasear = Accion(EInputActionValueType::Boolean);
	Usar = Accion(EInputActionValueType::Boolean);
	Ayuda = Accion(EInputActionValueType::Boolean);
	Apuntar = Accion(EInputActionValueType::Boolean);
	Atacar = Accion(EInputActionValueType::Boolean);
	Recargar = Accion(EInputActionValueType::Boolean);
	ArmaSiguiente = Accion(EInputActionValueType::Boolean);
	ArmaAnterior = Accion(EInputActionValueType::Boolean);
	Claxon = Accion(EInputActionValueType::Boolean);
	Gas = Accion(EInputActionValueType::Axis1D);
	for (const FKey& Tecla : {EKeys::One, EKeys::Two, EKeys::Three})
	{
		Contexto->MapKey(Sacar.Add_GetRef(Accion(EInputActionValueType::Boolean)), Tecla);
	}

	auto Niega = [this](bool bX, bool bY)
	{
		UInputModifierNegate* M = NewObject<UInputModifierNegate>(Contexto);
		M->bX = bX;
		M->bY = bY;
		M->bZ = false;
		return M;
	};
	auto Teclas = [&](TConstArrayView<FKey> Lista, bool bAdelante, bool bAlReves)
	{
		for (const FKey& Tecla : Lista)
		{
			FEnhancedActionKeyMapping& M = Contexto->MapKey(Mover, Tecla);
			if (bAlReves)
			{
				M.Modifiers.Add(Niega(true, false));
			}
			if (bAdelante)
			{
				M.Modifiers.Add(NewObject<UInputModifierSwizzleAxis>(Contexto));
			}
		}
	};
	Teclas({EKeys::W, EKeys::Up}, true, false);
	Teclas({EKeys::S, EKeys::Down}, true, true);
	Teclas({EKeys::D, EKeys::Right}, false, false);
	Teclas({EKeys::A, EKeys::Left}, false, true);
	Contexto->MapKey(Mover, EKeys::Gamepad_Left2D).Modifiers.Add(NewObject<UInputModifierDeadZone>(Contexto));

	Contexto->MapKey(Mirar, EKeys::Mouse2D).Modifiers.Add(Niega(false, true));
	FEnhancedActionKeyMapping& Palanca = Contexto->MapKey(Mirar, EKeys::Gamepad_Right2D);
	UInputModifierScalar* Escala = NewObject<UInputModifierScalar>(Contexto);
	Escala->Scalar = FVector(75, -55, 0);
	Palanca.Modifiers = {NewObject<UInputModifierDeadZone>(Contexto), NewObject<UInputModifierScaleByDeltaTime>(Contexto), Escala};

	auto Botones = [this](UInputAction* Que, TConstArrayView<FKey> Lista)
	{
		for (const FKey& Tecla : Lista)
		{
			Contexto->MapKey(Que, Tecla);
		}
	};
	Botones(Saltar, {EKeys::SpaceBar, EKeys::Gamepad_FaceButton_Bottom});
	Botones(Correr, {EKeys::LeftShift, EKeys::Gamepad_LeftThumbstick});
	Botones(Pasear, {EKeys::LeftAlt, EKeys::Gamepad_LeftShoulder});
	Botones(Usar, {EKeys::E, EKeys::Gamepad_FaceButton_Top});
	Botones(Ayuda, {EKeys::H});
	Botones(Apuntar, {EKeys::RightMouseButton, EKeys::Gamepad_LeftTrigger});
	Botones(Atacar, {EKeys::LeftMouseButton, EKeys::Gamepad_RightTrigger});
	Botones(Recargar, {EKeys::R, EKeys::Gamepad_FaceButton_Left});
	Botones(ArmaSiguiente, {EKeys::MouseScrollDown, EKeys::Gamepad_DPad_Right});
	Botones(ArmaAnterior, {EKeys::MouseScrollUp, EKeys::Gamepad_DPad_Left});
	Botones(Claxon, {EKeys::F, EKeys::Gamepad_RightThumbstick});
	Contexto->MapKey(Gas, EKeys::Gamepad_RightTriggerAxis);
	Contexto->MapKey(Gas, EKeys::Gamepad_LeftTriggerAxis).Modifiers.Add(Niega(true, false));
}
