/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AndroidResolver.Methods.cs
 * author:    taoye
 * created:   2026/5/11
 * descrip:   Android 依赖解析工具 —— 私有方法
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Xml.Linq;
using NovaFramework.Runtime;
using UnityEditor.PackageManager;
using UnityEngine;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class AndroidResolver
        {
            /// <summary>
            /// 确认 Framework 依赖及迁移已就绪后，调用 Unity EDM 的公开同步模板解析。
            /// </summary>
            private static void ExecuteResolveSync()
            {
                if (!TryGetFrameworkEdmReadiness(out string reason)) throw new InvalidOperationException(reason);
                const string typeName = "GooglePlayServices.PlayServicesResolver";
                const string methodName = "ResolveSync";

                Type resolverType = FindLoadedType("Google.JarResolver", typeName);
                if (resolverType == null)
                {
                    throw new InvalidOperationException($"[AndroidResolver] 未加载 Android 依赖解析器 {typeName}，请检查包安装及编辑器重载状态。");
                }

                MethodInfo method = resolverType.GetMethod(methodName, BindingFlags.Public | BindingFlags.Static, null, new[] { typeof(bool) }, null);
                if (method == null)
                {
                    throw new InvalidOperationException($"[AndroidResolver] 在类型 {typeName} 上未找到方法 {methodName}(bool)，请检查依赖解析器版本。");
                }

                if (method.ReturnType != typeof(bool))
                    throw new InvalidOperationException("[AndroidResolver] ResolveSync(bool) 未提供明确布尔完成结果。");
                RequireEnabledTemplatesReady(requireMainTemplate: true);

                try
                {
                    RequireExternalMavenArchives(resolverType);
                    // 仅已审同步入口拥有此作用域。EDM 的 CommandLine.Run 等待子进程退出后才通知 ResolveSync 完成。
                    // 不能把该环境作用域套给异步 Resolve；升级 EDM 时须重新核对完成链和 Gradle wrapper 的 JAVA_HOME 语义。
                    string javaHome = ResolveJavaHome(resolverType);
                    using (AndroidResolverJavaEnvironment.Begin(javaHome))
                    {
                        Log.Debug(LogTag.Editor, "[AndroidResolver] 开始执行 Android 依赖解析（forceResolution=true）...");
                        object invocationResult = method.Invoke(null, new object[] { true });
                        if (!(invocationResult is bool succeeded) || !succeeded)
                            throw new InvalidOperationException("[AndroidResolver] ResolveSync 已返回失败，依赖状态和生成目录不能视为有效结果。");
                        Log.Debug(LogTag.Editor, "[AndroidResolver] Android 依赖解析完成。");
                    }
                }
                catch (TargetInvocationException tie)
                {
                    throw new InvalidOperationException("[AndroidResolver] ResolveSync 执行异常。", tie.InnerException ?? tie);
                }
            }

            /// <summary>核对 Framework 要求的官方发行与实际载入的四个 EDM 程序集，读取操作不会触发插件初始化。</summary>
            internal static bool TryVerifyUnityEdmAssemblies(out string error)
            {
                return Verify("Google.JarResolver", "GooglePlayServices.PlayServicesResolver", out error) &&
                    Verify("Google.VersionHandler", "Google.VersionHandler", out error) &&
                    Verify("Google.VersionHandlerImpl", "Google.RunOnMainThread", out error) &&
                    Verify("Google.IOSResolver", "Google.IOSResolver", out error);

                static bool Verify(string assembly, string type, out string reason)
                {
                    return AndroidEdmCompatibilityContract.TryGetUnityIdentity(FindLoadedType(assembly, type), assembly + ".dll",
                        CancellationToken.None, out _, out reason);
                }
            }

            /// <summary>Unity EDM 2.2 仅转换工程内的源 AAR，工程外 file: 包仍可能被写入 Gradle 模板。</summary>
            internal static void RequireExternalMavenArchives(Type resolver, object dependencies = null)
            {
                string project = Directory.GetParent(Application.dataPath).FullName;
                var external = PackageInfo.GetAllRegisteredPackages()
                    .Where(package => package.source == PackageSource.Local && !IsMavenPathWithin(package.resolvedPath, project)).ToArray();
                if (external.Length == 0) return;

                // 使用已审解析器自身的 XML、程序化依赖及仓库展开结果，与它写入模板的坐标一致。
                IEnumerable<string> ReadKeys(string method) => ((IList<KeyValuePair<string, string>>)resolver
                    .GetMethod(method, BindingFlags.Public | BindingFlags.Static)
                    .Invoke(null, new[] { dependencies })).Select(pair => pair.Key);
                string[] specs = null;
                foreach (string repository in ReadKeys("GetRepos"))
                {
                    if (!Uri.TryCreate(repository, UriKind.Absolute, out Uri uri) || !uri.IsFile) continue;
                    // EDM 在 Unix 将绝对路径直接接在 file:/// 后面，产生 file:////private/...。
                    string local = repository.StartsWith("file:////", StringComparison.OrdinalIgnoreCase) && IOPath.DirectorySeparatorChar == '/'
                        ? Uri.UnescapeDataString(repository.Substring("file:///".Length)) : uri.LocalPath;
                    PackageInfo owner = external.FirstOrDefault(package => IsMavenPathWithin(local, package.resolvedPath));
                    if (owner == null) continue;
                    specs ??= ReadKeys("GetPackageSpecs").ToArray();
                    string missing = FindUnconvertedMavenDependency(local, specs);
                    if (missing != null)
                        throw new InvalidOperationException($"[AndroidResolver] 工程外的本地包 {owner.name} 为 {missing} 提供了 .srcaar，" +
                            "Gradle 尚无法从该仓库读取对应的 AAR。请从项目的包仓库安装该 SDK，或将本地包放入当前工程目录并更新 file: 引用，然后重新解析。");
                }
            }

            private static bool IsMavenPathWithin(string path, string root)
            {
                var comparison = IOPath.DirectorySeparatorChar == '\\' ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;
                root = IOPath.GetFullPath(root).TrimEnd(IOPath.DirectorySeparatorChar);
                path = IOPath.GetFullPath(path);
                return path.Equals(root, comparison) || path.StartsWith(root + IOPath.DirectorySeparatorChar, comparison);
            }

            /// <summary>仅核对当前 Gradle 使用的 Maven 坐标。允许同仓内其他版本、无关源包及已生成 AAR 的依赖。</summary>
            internal static string FindUnconvertedMavenDependency(string repository, IEnumerable<string> specs)
            {
                foreach (string spec in specs)
                {
                    string[] coordinate = spec.Split(':');
                    if (coordinate.Length != 3) continue;
                    string group = coordinate[0], artifact = coordinate[1], version = coordinate[2];
                    bool explicitAar = version.EndsWith("@aar", StringComparison.Ordinal);
                    if (explicitAar) version = version.Substring(0, version.Length - 4);
                    bool dynamic = version.EndsWith("+", StringComparison.Ordinal);
                    if (dynamic) version = version.Substring(0, version.Length - 1);
                    bool ValidName(string value) => value.Length > 0 && value != "." && value != ".." &&
                        value.All(c => char.IsLetterOrDigit(c) || c == '-' || c == '_' || c == '.');
                    if (!group.Split('.').All(ValidName) || !ValidName(artifact) || !ValidName(version) && !(dynamic && version.Length == 0)) continue;
                    string module = IOPath.Combine(repository, group.Replace('.', IOPath.DirectorySeparatorChar), artifact);
                    if (!Directory.Exists(module)) continue;
                    IEnumerable<string> versions = dynamic ? Directory.EnumerateDirectories(module).Select(IOPath.GetFileName)
                        .Where(candidate => candidate.StartsWith(version, StringComparison.Ordinal)) : new[] { version };
                    bool hasSource = false, hasArchive = false;
                    foreach (string candidate in versions)
                    {
                        string name = IOPath.Combine(module, candidate, artifact + "-" + candidate);
                        bool source = File.Exists(name + ".srcaar");
                        hasSource |= source;
                        if (!File.Exists(name + ".aar")) continue;
                        // 同时存在两种文件时，普通坐标仍由 POM 决定扩展名，显式 @aar 则可直接使用。
                        string pom = name + ".pom";
                        hasArchive |= !source || explicitAar || !File.Exists(pom) ||
                            !XElement.Load(pom).Elements().Any(element => element.Name.LocalName == "packaging" && element.Value.Trim() == "srcaar");
                    }
                    if (hasSource && !hasArchive) return spec;
                }
                return null;
            }

            /// <summary>只读已加载的指定程序集。调用前另核对包、文件摘要、MVID 和唯一性。</summary>
            private static Type FindLoadedType(string assemblyName, string typeName)
            {
                foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
                {
                    if (assembly.GetName().Name == assemblyName)
                        return assembly.GetType(typeName, throwOnError: false);
                }
                return null;
            }
        }
    }
}
