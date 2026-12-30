using UnrealBuildTool;

public class LatinaSurTarget : TargetRules
{
	public LatinaSurTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V8;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
		ExtraModuleNames.Add("LatinaSur");
	}
}
