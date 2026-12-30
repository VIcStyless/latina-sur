#include "LatinaSurMapaToolset.h"
#include "Modules/ModuleManager.h"
#include "ToolsetRegistry/UToolsetRegistry.h"

class FLatinaSurEditorModule : public IModuleInterface
{
	virtual void StartupModule() override
	{
		UToolsetRegistry::RegisterToolsetClass(ULatinaSurMapaToolset::StaticClass());
	}

	virtual void ShutdownModule() override
	{
		if (UObjectInitialized())
		{
			UToolsetRegistry::UnregisterToolsetClass(ULatinaSurMapaToolset::StaticClass());
		}
	}
};

IMPLEMENT_MODULE(FLatinaSurEditorModule, LatinaSurEditor)