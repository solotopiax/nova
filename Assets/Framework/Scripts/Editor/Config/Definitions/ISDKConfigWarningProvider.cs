/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  ISDKConfigWarningProvider.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   随 SDK 编辑器声明的配置校验提示
 ***************************************************************/

using System.Collections.Generic;
using NovaFramework.Runtime;

namespace NovaFramework.Editor
{
    /// <summary>SDK 可以为当前启用的配置提供只读校验提示。</summary>
    public interface ISDKConfigWarningProvider
    {
        /// <summary>读取当前平台已启用的配置。无提示时返回 null。</summary>
        /// <param name="platform">当前目标平台。</param>
        /// <param name="enabledConfigs">按导出白名单过滤的配置。</param>
        string GetConfigWarning(PlatformType platform, IReadOnlyList<ISDKPluginConfig> enabledConfigs);
    }
}
