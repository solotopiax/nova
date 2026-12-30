/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.CheckUpdate.Definitions.cs
 * author:    taoye
 * created:   2026/4/28
 * descrip:   CheckUpdate 工具 —— 嵌套类型定义
 ***************************************************************/

using System.Collections.Generic;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class CheckUpdate
        {
            /// <summary>
            /// 单个包的版本更新信息（immutable，构造器赋值）。
            /// </summary>
            public sealed class UpdateInfo
            {
                /// <summary>
                /// UPM 包名（如 com.solotopia.nova.framework）。
                /// </summary>
                public string PackageName { get; }

                /// <summary>
                /// 当前已安装版本号。当前版本不可展示时为 null，升级资格仍按实际版本判定。
                /// </summary>
                public string CurrentVersion { get; }

                /// <summary>已核实可以升级，但不向当前用户展示已安装版本号。</summary>
                internal bool CurrentVersionHidden { get; private set; }

                /// <summary>
                /// 远端最新版本号。
                /// </summary>
                public string LatestVersion { get; }

                /// <summary>查询时的仓库与日志目标摘要。直接构造的外部条目保留原有的来源分组语义。</summary>
                internal string ChangelogKey { get; }

                /// <summary>记录一次查询或会话恢复的目标身份。只在本地比较，不保存仓库地址。</summary>
                internal UpdateInfo(string packageName, string currentVersion, string latestVersion, string changelogKey)
                    : this(packageName, currentVersion, latestVersion)
                {
                    ChangelogKey = changelogKey;
                }

                /// <summary>已查过仓库的条目必须与当前地址一致。旧会话缺少来源摘要时需要重新检查。</summary>
                internal bool MatchesChangelog(string registryUrl) =>
                    !string.IsNullOrWhiteSpace(registryUrl) && (ChangelogKey == null ||
                        ChangelogKey == PlugPals.ChangelogKey(registryUrl, PackageName, LatestVersion));

                /// <summary>
                /// 构造包版本更新信息。
                /// </summary>
                /// <param name="packageName">包名。</param>
                /// <param name="currentVersion">本地已安装版本。</param>
                /// <param name="latestVersion">远端最新版本。</param>
                public UpdateInfo(string packageName, string currentVersion, string latestVersion)
                {
                    PackageName = packageName;
                    CurrentVersion = currentVersion;
                    LatestVersion = latestVersion;
                }

                /// <summary>隐藏本地版本号时仍保留目标日志所属的仓库，避免把内部云结果引向公网。</summary>
                internal UpdateInfo WithoutCurrentVersion() =>
                    new UpdateInfo(PackageName, null, LatestVersion, ChangelogKey) { CurrentVersionHidden = true };
            }

            /// <summary>
            /// 单个本地自然日的跳过提示记录。
            /// </summary>
            private sealed class SkipConfig
            {
                /// <summary>
                /// 勾选日期（yyyy-MM-dd）。旧存档缺少日期时直接视为过期。
                /// </summary>
                public string LocalDate;

                /// <summary>
                /// 跳过记录（带仓库前缀的包名 -> 被跳过的最新版本）。
                /// </summary>
                public Dictionary<string, string> SkipVersions = new Dictionary<string, string>();
            }
        }
    }
}
