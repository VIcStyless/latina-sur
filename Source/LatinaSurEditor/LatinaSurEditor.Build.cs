using UnrealBuildTool;

public class LatinaSurEditor : ModuleRules
{
	public LatinaSurEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] { "AsyncFunctionResult", "Core", "CoreUObject", "Engine", "LatinaSur", "ToolsetRegistry" });
		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"AssetRegistry", "ImageCore", "ImageWrapper", "Json", "MeshDescription", "PhysicsCore", "Projects", "RenderCore", "RHI", "StaticMeshDescription", "ToolsetCore", "UnrealEd"
		});
	}
}