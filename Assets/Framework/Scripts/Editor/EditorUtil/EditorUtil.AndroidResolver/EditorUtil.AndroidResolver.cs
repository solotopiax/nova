/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AndroidResolver.cs
 * author:    taoye
 * created:   2026/5/11
 * descrip:   Android 依赖解析工具 —— 公开接口
 ***************************************************************/

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        /// <summary>
        /// 通过当前工程实际加载的 Unity EDM 或 Google EDM4U 解析 Android 依赖。
        /// 两者使用同名预编译程序集，框架在调用前核对加载来源和发行文件。
        /// </summary>
        public static partial class AndroidResolver
        {
            /// <summary>
            /// 调用 GooglePlayServices.PlayServicesResolver.ResolveSync(true) 并检查同步结果。
            /// Unity EDM 2.2.0 在已启用的主 Gradle 模板中登记依赖，实际 Maven 下载由后续构建完成。
            /// Google EDM4U 1.2.188/1.2.190 保留原有模板与直接下载模式，以及下载用的 Gradle 配置恢复。
            /// 解析期间沿用当前 Unity JDK，返回时恢复进程环境。解析器未适配、模板缺失或解析失败时抛出异常。
            /// </summary>
            public static void Resolve()
            {
                ExecuteResolveSync();
            }
        }
    }
}
