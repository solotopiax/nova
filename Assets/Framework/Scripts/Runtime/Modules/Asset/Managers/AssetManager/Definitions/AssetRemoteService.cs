/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AssetRemoteService.cs
 * author:    taoye
 * created:   2026/5/14
 * descrip:   YooAsset 远端寻址实现
 ***************************************************************/

using System;
using System.Collections.Generic;
using UnityEngine;
using YooAsset;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// YooAsset 远端寻址服务，按主/备地址模板替换占位符 {Platform} {Channel} {Package} {Version}。
    /// Platform 使用 PlatformType 枚举名（宏判定，不依赖 ConfigRuntimeSO，保证启动期可用）。
    /// Channel 使用 Config 导出时同步到 AssetComponent 的启动期快照。
    /// Version 使用 Application.version（PlayerSettings Bundle Version）。
    /// </summary>
    public sealed class AssetRemoteService : IRemoteService
    {
        /// <summary>
        /// 平台枚举值；由编译宏决定，不依赖运行时配置。
        /// </summary>
        private readonly PlatformType m_Platform;
        /// <summary>
        /// Config 导出时写入场景的渠道快照。
        /// </summary>
        private readonly ChannelType m_Channel;
        /// <summary>
        /// 当前使用的资源包名。
        /// </summary>
        private readonly string m_Package;
        /// <summary>
        /// App 版本号（Application.version）。
        /// </summary>
        private readonly string m_Version;
        /// <summary>
        /// 已替换占位符的 URL 前缀缓存。
        /// </summary>
        private readonly string[] m_RemoteBaseUrls;

        /// <summary>
        /// 已替换占位符的白名单版本元数据根地址缓存。
        /// </summary>
        private readonly string[] m_MetadataBaseUrls;

        /// <summary>
        /// 常规与白名单元数据根地址的去重合集，供 BaseUrls 返回。
        /// </summary>
        private readonly string[] m_AllBaseUrls;

        /// <summary>
        /// WebGL 远端元数据计划耗尽后临时使用的首包根地址；仅影响 version/hash/bytes。
        /// </summary>
        private string m_WebGLBuiltinMetadataRootUrl;

        /// <summary>
        /// 已完成平台、包名与版本占位符替换的远端基地址。
        /// </summary>
        public IReadOnlyList<string> BaseUrls => m_AllBaseUrls;

        /// <summary>
        /// 构造远端寻址服务。
        /// </summary>
        /// <param name="hostServerUrl">主下载地址配置值，默认应为完整 URL 模板。</param>
        /// <param name="hostServerUrlFallback">备用下载地址配置值，可为空。</param>
        /// <param name="package">当前使用的资源包名。</param>
        public AssetRemoteService(string hostServerUrl, string hostServerUrlFallback, string package)
            : this(hostServerUrl, hostServerUrlFallback, package, ChannelType.None, null, null)
        {
        }

        /// <summary>
        /// 构造带启动期渠道快照的远端寻址服务。
        /// </summary>
        /// <param name="hostServerUrl">主下载地址配置值。</param>
        /// <param name="hostServerUrlFallback">备用下载地址配置值，可为空。</param>
        /// <param name="package">当前使用的资源包名。</param>
        /// <param name="channel">Config 导出时同步的渠道快照。</param>
        public AssetRemoteService(
            string hostServerUrl,
            string hostServerUrlFallback,
            string package,
            ChannelType channel)
            : this(hostServerUrl, hostServerUrlFallback, package, channel, null, null)
        {
        }

        /// <summary>
        /// 构造可为白名单设备单独指定版本元数据根地址的远端寻址服务。
        /// </summary>
        public AssetRemoteService(
            string hostServerUrl,
            string hostServerUrlFallback,
            string package,
            ChannelType channel,
            string metadataRootUrl,
            string metadataRootUrlFallback)
            : this(package, channel, new[] { hostServerUrl, hostServerUrlFallback },
                new[] { metadataRootUrl, metadataRootUrlFallback })
        {
        }

        /// <summary>
        /// 构造时分别冻结常规地址和白名单版本元数据地址。两组都以主地址开头，后续为有序备用地址。
        /// </summary>
        internal AssetRemoteService(string package, ChannelType channel,
            IReadOnlyList<string> remoteUrls, IReadOnlyList<string> metadataUrls)
        {
            m_Platform = Util.UrlTemplate.ResolveRuntimePlatform();
            m_Channel = channel;
            m_Package = package;
            m_Version = Application.version;
            m_RemoteBaseUrls = BuildRemoteUrlCache(remoteUrls);
            m_MetadataBaseUrls = BuildRemoteUrlCache(metadataUrls);
            m_AllBaseUrls = MergeBaseUrls(m_RemoteBaseUrls, m_MetadataBaseUrls);
            if (m_RemoteBaseUrls.Length == 0)
            {
                Log.Error(LogTag.Asset, "AssetRemoteService 未解析到任何常规远端地址。请配置热更 URL。");
            }
        }

        /// <summary>
        /// 返回主备 URL 列表，按优先级排列。
        /// </summary>
        /// <param name="fileName">YooAsset 请求的文件名。</param>
        /// <returns>按优先级排列的新候选列表；无可用根地址时可能为空。</returns>
        public IReadOnlyList<string> GetRemoteUrls(string fileName)
        {
            var urls = new List<string>(m_AllBaseUrls.Length);
            if (IsVersionMetadataFile(fileName))
            {
                if (!string.IsNullOrEmpty(m_WebGLBuiltinMetadataRootUrl))
                {
                    AppendFileUrls(urls, new[] { m_WebGLBuiltinMetadataRootUrl }, fileName);
                    return urls;
                }
                AppendFileUrls(urls, m_MetadataBaseUrls, fileName);
            }
            AppendFileUrls(urls, m_RemoteBaseUrls, fileName);
            return urls;
        }

        /// <summary>
        /// 临时把版本元数据请求切换到 WebGL 首包根地址；Bundle 地址保持不变。
        /// </summary>
        internal void BeginWebGLBuiltinMetadataFallback(string builtinPackageRootUrl)
        {
            m_WebGLBuiltinMetadataRootUrl = NormalizeBaseUrl(builtinPackageRootUrl);
        }

        /// <summary>
        /// 结束 WebGL 首包元数据回退，恢复常规远端候选。
        /// </summary>
        internal void EndWebGLBuiltinMetadataFallback()
        {
            m_WebGLBuiltinMetadataRootUrl = null;
        }

        /// <summary>
        /// 按运行时上下文替换模板占位符。
        /// </summary>
        /// <param name="template">URL 模板。</param>
        /// <returns>替换后的 URL 前缀。</returns>
        private string ApplyTemplate(string template)
        {
            return Util.UrlTemplate.Resolve(
                template,
                m_Platform,
                m_Channel,
                m_Package,
                m_Version);
        }

        /// <summary>按配置顺序解析每个模板，略过空值和重复根地址，保留首次出现的位置。</summary>
        private string[] BuildRemoteUrlCache(IReadOnlyList<string> configuredUrls)
        {
            var urls = new List<string>(configuredUrls.Count);
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < configuredUrls.Count; i++)
            {
                string resolved = ResolveRemoteBaseUrl(configuredUrls[i]);
                if (!string.IsNullOrEmpty(resolved) && seen.Add(resolved))
                {
                    urls.Add(resolved);
                }
            }
            return urls.ToArray();
        }

        /// <summary>
        /// 判断 YooAsset 请求是否属于运行时版本元数据。
        /// 按当前 YooAssetSettings 的 PackageFilePrefix 识别 version、hash 与 bytes 文件。
        /// </summary>
        private bool IsVersionMetadataFile(string fileName)
        {
            if (string.IsNullOrEmpty(fileName))
            {
                return false;
            }

            string packageVersionFileName = YooAssetConfiguration.GetPackageVersionFileName(m_Package);
            if (string.Equals(fileName, packageVersionFileName, StringComparison.Ordinal))
            {
                return true;
            }

            const string versionExtension = ".version";
            string metadataPrefix = packageVersionFileName.Substring(
                0,
                packageVersionFileName.Length - versionExtension.Length) + "_";
            if (!fileName.StartsWith(metadataPrefix, StringComparison.Ordinal))
            {
                return false;
            }

            string extension = fileName.EndsWith(".hash", StringComparison.Ordinal)
                ? ".hash"
                : fileName.EndsWith(".bytes", StringComparison.Ordinal)
                    ? ".bytes"
                    : null;
            return extension != null && fileName.Length > metadataPrefix.Length + extension.Length;
        }

        /// <summary>
        /// 将一组根地址拼接文件名追加到结果，并按完整 URL 去重。
        /// </summary>
        private static void AppendFileUrls(List<string> result, IReadOnlyList<string> baseUrls, string fileName)
        {
            for (int i = 0; i < baseUrls.Count; i++)
            {
                string url = $"{baseUrls[i]}/{fileName}";
                if (!result.Contains(url))
                {
                    result.Add(url);
                }
            }
        }

        /// <summary>
        /// 合并常规与元数据根地址，保留优先级并忽略大小写去重。
        /// </summary>
        private static string[] MergeBaseUrls(IReadOnlyList<string> regular, IReadOnlyList<string> metadata)
        {
            List<string> result = new List<string>(regular.Count + metadata.Count);
            AppendUniqueBaseUrls(result, regular);
            AppendUniqueBaseUrls(result, metadata);
            return result.ToArray();
        }

        private static void AppendUniqueBaseUrls(List<string> result, IReadOnlyList<string> source)
        {
            for (int i = 0; i < source.Count; i++)
            {
                if (!result.Exists(value => string.Equals(value, source[i], StringComparison.OrdinalIgnoreCase)))
                {
                    result.Add(source[i]);
                }
            }
        }

        /// <summary>
        /// 解析单个远端前缀地址。
        /// </summary>
        /// <param name="configuredValue">业务层配置值，默认应为完整 URL 模板。</param>
        /// <returns>可用远端前缀；解析失败返回 null。</returns>
        private string ResolveRemoteBaseUrl(string configuredValue)
        {
            string resolved = ResolveConfiguredUrl(configuredValue);
            if (!string.IsNullOrWhiteSpace(resolved))
            {
                return NormalizeBaseUrl(ApplyTemplate(resolved));
            }

            return null;
        }

        /// <summary>
        /// 直接按 URL 解析配置值。
        /// </summary>
        /// <param name="configuredValue">业务层配置值。</param>
        /// <returns>解析得到的完整远端前缀 URL；失败返回 null。</returns>
        private static string ResolveConfiguredUrl(string configuredValue)
        {
            if (string.IsNullOrWhiteSpace(configuredValue))
            {
                return null;
            }

            return LooksLikeDirectUrl(configuredValue) ? configuredValue : null;
        }

        /// <summary>
        /// 只检查 http/https 前缀，不完整校验 URI。
        /// </summary>
        /// <param name="value">待判断的配置值。</param>
        /// <returns>有 http/https 前缀时返回 true。</returns>
        private static bool LooksLikeDirectUrl(string value)
        {
            return value.StartsWith("http://", StringComparison.OrdinalIgnoreCase)
                   || value.StartsWith("https://", StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>
        /// 统一去除末尾斜杠，避免与文件名拼接时出现双斜杠。
        /// </summary>
        /// <param name="url">远端前缀地址。</param>
        /// <returns>标准化后的远端前缀地址。</returns>
        private static string NormalizeBaseUrl(string url)
        {
            return string.IsNullOrWhiteSpace(url) ? null : url.TrimEnd('/');
        }
    }
}
