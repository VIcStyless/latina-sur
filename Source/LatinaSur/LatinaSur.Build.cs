using UnrealBuildTool;

public class LatinaSur : ModuleRules
{
	public LatinaSur(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		bUseUnity = false;                      // cada fichero, por su cuenta: así no chocan los nombres cortos de unos con los de otros

		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "DeveloperSettings" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore", "PhysicsCore", "RenderCore" });
	}
}
