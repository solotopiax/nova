/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialServiceSettings.cs
 * author:    Nova
 * created:   2026/12/10
 * descrip:   编辑器物料服务连接设置和项目令牌作用域
 ***************************************************************/

using System;
using System.IO;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 编辑器统一指定物料服务。工程内每个 ConfigMaster 单独绑定项目只读令牌。
            /// </summary>
            internal sealed class MaterialServiceSettings
            {
                // 接入时只填 HTTPS 根地址，接口路径由 MaterialService 追加。留空时绝不发出令牌。
                private const string ServiceRoot = "https://t-nova-admin.ahameet.com";

                /// <summary>
                /// 项目成员在此选择项目并复制客户端令牌。链接不携带项目标识或凭据。
                /// </summary>
                internal const string ProjectSettingsUrl = ServiceRoot + "/#/project/settings";

                // 使用系统信任的证书时保持 null。仅在需要固定叶证书时填写 SHA-256 指纹。
                private const string PinnedCertificateSha256 = null;
                internal Uri Origin { get; private set; }
                internal string CertificateSha256 { get; private set; }
                private string m_ProjectRoot;

                /// <summary>
                /// 按打开窗口时选中的真实资产绑定令牌，不使用可能指向其他示例的全局激活配置。
                /// </summary>
                internal MaterialTokenStore TokensFor(ConfigMasterSO master)
                {
                    if (Origin == null) return null;
                    string guid = AssetDatabase.AssetPathToGUID(AssetDatabase.GetAssetPath(master));
                    return new MaterialTokenStore(m_ProjectRoot, guid, Origin);
                }

                /// <summary>
                /// 一次打开只绑定一个内置来源，工程文件和环境变量不能重定向此请求。
                /// </summary>
                internal static MaterialServiceSettings Load()
                {
                    return Resolve(ServiceRoot, Path.GetDirectoryName(Application.dataPath), PinnedCertificateSha256);
                }

                /// <summary>
                /// 校验本次连接并固定工程根目录。未接入时仍允许编辑输入，不创建无来源的令牌文件。
                /// </summary>
                internal static MaterialServiceSettings Resolve(string serviceRoot, string projectRoot, string certificateSha256 = null)
                {
                    var settings = new MaterialServiceSettings();
                    if (string.IsNullOrWhiteSpace(serviceRoot)) return settings;
                    settings.Origin = MaterialService.Origin(serviceRoot);
                    if (certificateSha256 != null)
                    {
                        if (settings.Origin.Scheme != Uri.UriSchemeHttps ||
                            !Regex.IsMatch(certificateSha256, @"\A[0-9a-fA-F]{64}\z", RegexOptions.CultureInvariant))
                            throw new InvalidDataException("物料服务证书设置无效，请联系研发。");
                        settings.CertificateSha256 = certificateSha256.ToUpperInvariant();
                    }
                    settings.m_ProjectRoot = Path.GetFullPath(projectRoot);
                    return settings;
                }
            }
        }
    }
}
