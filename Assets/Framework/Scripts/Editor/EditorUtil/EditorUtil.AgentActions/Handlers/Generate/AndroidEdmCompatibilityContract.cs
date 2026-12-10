/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AndroidEdmCompatibilityContract.cs
 * author:    taoye
 * created:   2026/11/16
 * descrip:   Android 依赖解析器的官方预编译发行身份
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using System.Threading;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor.Compilation;
using UnityEditor.PackageManager;
using UnityEngine;
using Path = System.IO.Path;

namespace NovaFramework.Editor
{
    /// <summary>
    /// Unity EDM 与 Google EDM4U 分别验证。同名 DLL 不代表两套解析器的行为与受管写入相同。
    /// 1.2.188 与 1.2.190 的 Android 解析、模板、Java、设置及 Version Handler 主处理实现相同；
    /// 官方 DLL 逐方法 IL 比较仅各自版本常量初始化不同，JarResolver 内嵌资源相同。
    /// 1.2.190 的 iOS 差异位于独立 Swift 包构建后支路，不扩展本合同的 Android 写入范围。
    /// 裸 DLL 是官方固定产物，摘要可跨项目复用；源码编译包不能使用此合同。
    /// </summary>
    internal static class AndroidEdmCompatibilityContract
    {
        private const string PackageName = "com.google.external-dependency-manager";
        private const string FrameworkPackageName = "com.solotopia.nova.framework";
        internal const string UnityPackageName = "com.unity.external-dependency-manager";

        /// <summary>读取已注册 Framework 包或已核对的开发仓本地包所声明的 EDM 版本。</summary>
        internal static string UnityPackageVersion
        {
            get
            {
                var framework = PackageInfo.FindForAssetPath("Packages/" + FrameworkPackageName + "/package.json");
                if (framework == null) return ReadDevelopmentUnityEdmVersion();
                return framework.dependencies?.Where(dependency => dependency.name == UnityPackageName)
                    .Select(dependency => dependency.version).FirstOrDefault();
            }
        }

        /// <summary>Unity 从 Assets 编译开发仓 Framework 且未将其注册为包时，从工程清单绑定的源码包读取版本。</summary>
        private static string ReadDevelopmentUnityEdmVersion()
        {
            string assemblyName = typeof(AndroidEdmCompatibilityContract).Assembly.GetName().Name;
            if (CompilationPipeline.GetAssemblyDefinitionFilePathFromAssemblyName(assemblyName) !=
                "Assets/Framework/Scripts/Editor/NovaFramework.Editor.asmdef") return null;

            string projectRoot = Path.GetDirectoryName(Application.dataPath);
            try
            {
                var projectManifest = JObject.Parse(File.ReadAllText(Path.Combine(projectRoot, "Packages", "manifest.json")));
                if (!(projectManifest["dependencies"] is JObject dependencies) ||
                    dependencies[FrameworkPackageName] is not JValue { Value: "file:../Assets/Framework" }) return null;

                var frameworkManifest = JObject.Parse(File.ReadAllText(Path.Combine(Application.dataPath, "Framework", "package.json")));
                if (frameworkManifest["name"] is not JValue { Value: FrameworkPackageName } ||
                    !(frameworkManifest["dependencies"] is JObject frameworkDependencies)) return null;

                return (frameworkDependencies[UnityPackageName] as JValue)?.Value as string;
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or JsonException)
            {
                // 包清单在写入中或不可读时仍保持未就绪，由下一次包注册或解析检查重新读取。
                return null;
            }
        }

        /// <summary>只查维护方已核对的发行身份；不从当前文件或调用方输入生成信任条目。</summary>
        internal static bool TryGetAuditedIdentity(string version, string dllName, out string sha256, out string mvid)
        {
            sha256 = mvid = null;
            switch (version + "/" + dllName)
            {
                case "1.2.188/Google.JarResolver.dll":
                    sha256 = "75283de7763a24b04bf29f75fa1f90fe6113ef8cf99cf89edc67ffe8e7b3c9d0";
                    mvid = "f55ed918-6037-46ea-9954-936cacb5de0b"; break;
                case "1.2.188/Google.VersionHandlerImpl.dll":
                    sha256 = "c3a6d0419b41b0cbc7ad518b0cc2b311af043b5d71ed709ea3baa576b79862ce";
                    mvid = "57534187-1fe2-4de8-b0f0-c598228153ae"; break;
                case "1.2.188/Google.PackageManagerResolver.dll":
                    sha256 = "fba008a3876e13ec9acaff7e4dc75f88781c4ab16416648cf37ab939be6e1699";
                    mvid = "722dd370-da1f-4152-8c4e-276677b83385"; break;
                case "1.2.188/Google.IOSResolver.dll":
                    sha256 = "ca00858a5f4a657e949480015124f9c783ea80c42bb6000a9c5ec0112ffa5ca5";
                    mvid = "38a009e7-a985-40fe-b3c8-6f87b1103a7e"; break;
                case "1.2.190/Google.JarResolver.dll":
                    sha256 = "4e2505ada8d6c11bcf0b536e45bc3d02cc72b717f8440cb6c3e319410ac4dcb8";
                    mvid = "c76949a2-a9a0-41ed-9587-d079b2261ac1"; break;
                case "1.2.190/Google.VersionHandlerImpl.dll":
                    sha256 = "bbd72cc7552ff2d258b42bae7a1698982f3ba4721944f01cc3833fe1da688d48";
                    mvid = "f242991e-2577-43fa-a086-468d2aaccdf6"; break;
                case "1.2.190/Google.PackageManagerResolver.dll":
                    sha256 = "41ab4d76b4d8b8ade0a9a935c5c70e66ad1f8f3b56650a530208567d1cadb282";
                    mvid = "07414ca3-4191-4d75-9b29-fbbbfabcf188"; break;
                case "1.2.190/Google.IOSResolver.dll":
                    sha256 = "4fa2366a90725fcbca87816d6ce66dadf7b8024e017c998324aae2445a20ec48";
                    mvid = "b904e322-8696-4277-ae04-88eb067cea07"; break;
                default: return false;
            }
            return true;
        }

        /// <summary>校验真实包、唯一已加载程序集、官方文件路径、完整 DLL 与 MVID。</summary>
        internal static bool TryVerifyType(Type type, string dllName, CancellationToken token, out string error)
            => TryGetIdentity(type, dllName, token, out _, out error);

        /// <summary>返回进入当前计划摘要的实际发行身份；未适配版本、替换文件及同名歧义均阻断。</summary>
        internal static bool TryGetIdentity(Type type, string dllName, CancellationToken token,
            out string identity, out string error)
        {
            identity = null;
            error = null;
            if (type == null) { error = "EDM4U 类型尚未加载。"; return false; }
            PackageInfo package = PackageInfo.FindForAssembly(type.Assembly);
            if (package?.name != PackageName ||
                !TryGetAuditedIdentity(package.version, dllName, out string expectedSha, out string expectedMvid))
            {
                error = "EDM4U 版本尚未适配受控 Android 解析：" + (package?.version ?? "未知包来源") +
                    "；当前已审官方 UPM 版本为 1.2.188、1.2.190。";
                return false;
            }
            return TryVerifyFile(type, dllName, Path.Combine(package.resolvedPath, "ExternalDependencyManager",
                "Editor", package.version, dllName), package.version, expectedSha, expectedMvid, token, out identity, out error);
        }

        /// <summary>识别真实加载的 Unity 包内 DLL，不据此授予未核验版本的执行权限。</summary>
        internal static PackageInfo GetLoadedUnityPackage(Type type, string dllName)
        {
            if (type == null || string.IsNullOrEmpty(dllName) || type.Assembly.IsDynamic ||
                dllName != type.Assembly.GetName().Name + ".dll" || string.IsNullOrEmpty(type.Assembly.Location))
                return null;
            PackageInfo package = PackageInfo.FindForAssetPath("Packages/" + UnityPackageName + "/package.json");
            if (package?.name != UnityPackageName || string.IsNullOrEmpty(package.resolvedPath)) return null;
            string expected = Path.GetFullPath(Path.Combine(package.resolvedPath, "Editor", "EDM", dllName));
            return Path.GetFullPath(type.Assembly.Location) == expected ? package : null;
        }

        /// <summary>独立核对 Unity Registry 发行中的预编译 DLL，Google 兼容占位包不提供这些文件。</summary>
        internal static bool TryGetUnityIdentity(Type type, string dllName, CancellationToken token,
            out string identity, out string error)
        {
            identity = null;
            error = null;
            if (type == null) { error = "Unity EDM 类型尚未加载。"; return false; }
            string sha;
            string mvid;
            switch (dllName)
            {
                case "Google.JarResolver.dll":
                    sha = "c25ab6442a02786beddc7d9a3d291c616409b58b1bc208cb371bb6d3f1a0b902";
                    mvid = "318bf405-3e0f-454f-9f2c-039322ce0899"; break;
                case "Google.VersionHandlerImpl.dll":
                    sha = "a6192c2b98a121d0e86eb2b235d0251e09f2dfcb23118108671457a09b268912";
                    mvid = "3a7eccc1-07d4-4f8d-8678-496f0df573fd"; break;
                case "Google.VersionHandler.dll":
                    sha = "76d2e5ec1d3d5347a57f2b8f47c19d7823160f2fa9b83b70085c6d497230ee8e";
                    mvid = "a15f7cea-c18b-4d5b-87ec-309cc2fe0860"; break;
                case "Google.IOSResolver.dll":
                    sha = "f3a0626ff179fcbc29e63c37133185b055925acda6ab68a43f8c79024089d177";
                    mvid = "65d5140a-1fd9-4da3-bf98-42b204a38a33"; break;
                default: error = "Unity EDM 不包含已核验的 " + dllName; return false;
            }
            PackageInfo package = GetLoadedUnityPackage(type, dllName);
            string requiredVersion = UnityPackageVersion;
            if (package == null || string.IsNullOrEmpty(requiredVersion) || package.version != requiredVersion)
            {
                error = "Framework 声明的 Unity EDM 版本为 " + (requiredVersion ?? "尚未注册") + "，实际加载的是" +
                    (package?.version ?? "其他来源的程序集") + "。";
                return false;
            }
            return TryVerifyFile(type, dllName, Path.Combine(package.resolvedPath, "Editor", "EDM", dllName),
                package.name + "@" + package.version, sha, mvid, token, out identity, out error);
        }

        private static bool TryVerifyFile(Type type, string dllName, string expectedPath, string release,
            string expectedSha, string expectedMvid, CancellationToken token, out string identity, out string error)
        {
            identity = null;
            error = null;
            try
            {
                string path = Path.GetFullPath(expectedPath);
                string assemblyName = Path.GetFileNameWithoutExtension(dllName);
                Type[] loadedTypes = AppDomain.CurrentDomain.GetAssemblies()
                    .Select(assembly => assembly.GetType(type.FullName, false)).Where(candidate => candidate != null).Distinct().ToArray();
                if (type.Assembly.GetName().Name != assemblyName ||
                    loadedTypes.Length != 1 || loadedTypes[0] != type ||
                    AppDomain.CurrentDomain.GetAssemblies().Count(assembly => assembly.GetName().Name == assemblyName) != 1 ||
                    Path.GetFullPath(type.Assembly.Location) != path || !File.Exists(path) ||
                    type.Module.ModuleVersionId.ToString("D") != expectedMvid ||
                    GenerateActionCommon.ComputeFileHash(path, token) != expectedSha)
                { error = "EDM 官方发行文件的加载位置、DLL 或 MVID 不匹配：" + release + "/" + dllName; return false; }
                identity = release + "|" + dllName + "|" + expectedSha + "|" + expectedMvid + "|" + path;
                return true;
            }
            catch (Exception exception) when (!(exception is OperationCanceledException))
            { error = "EDM 发行身份读取失败：" + exception.GetType().Name; return false; }
        }
    }
}
