/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.AutomaticWindowGate.cs
 * author:    taoye
 * created:   2026/11/16
 * descrip:   Nova 自动提示窗口的只读等待判断
 ***************************************************************/

using UnityEditor;
using UnityEngine;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        /// <summary>只协调 Nova 自动提示的展示时机，不关闭窗口、不替代用户确认，也不识别所有第三方原生模态。</summary>
        internal static class AutomaticWindowGate
        {
            /// <summary>只读查版本、展示重要声明和展示普通更新各自等待实际依赖。</summary>
            internal enum Stage { RegistryQuery, ImportantNotice, UpdateWindow }

            /// <summary>读取当前 Editor 和工程包变更状态，展示时另核对重要声明优先级。</summary>
            /// <param name="stage">调用方正在查询版本或准备展示的窗口类型。</param>
            /// <returns>中文等待原因；空字符串表示当前阶段可以继续。</returns>
            internal static string ReadWaitReason(Stage stage)
            {
                return EvaluateWaitReason(Application.isBatchMode, EditorApplication.isCompiling, EditorApplication.isUpdating,
                    EditorApplication.isPlayingOrWillChangePlaymode, AgentSkills.IsProjectPackageInstallActive || PlugPals.IsResolvePackagesQueued,
                    ImportantUpdates.IsPresentationShowing, ImportantUpdates.IsPresentationPending, stage);
            }

            /// <summary>工程包变更影响版本读取，重要声明只影响窗口展示；主机插件核验可独立进行。</summary>
            /// <param name="batchMode">是否以无界面模式运行。</param>
            /// <param name="compiling">是否正在编译。</param>
            /// <param name="updating">是否正在导入或更新。</param>
            /// <param name="playing">是否运行或切换运行模式。</param>
            /// <param name="packageChange">是否正在写入工程包或已安排包解析。</param>
            /// <param name="importantShowing">是否正在确认重要声明。</param>
            /// <param name="importantPending">是否有重要声明检查或确认尚未结束。</param>
            /// <param name="stage">当前阶段决定是否需要等待其他窗口。</param>
            /// <returns>可读等待原因；不会把本次没有阻止展示解释为环境验收成功。</returns>
            internal static string EvaluateWaitReason(bool batchMode, bool compiling, bool updating, bool playing,
                bool packageChange, bool importantShowing, bool importantPending, Stage stage)
            {
                if (batchMode) return "无界面模式不自动打开提示窗口。";
                if (compiling) return "等待 Unity 编译完成。";
                if (updating) return "等待 Unity 导入和包更新完成。";
                if (playing) return "等待退出运行模式。";
                if (packageChange) return "等待当前工程的包安装或解析。";
                if (stage == Stage.RegistryQuery) return string.Empty;
                if (importantShowing) return "等待当前重要升级说明的人工确认。";
                if (stage == Stage.UpdateWindow && importantPending) return "等待重要升级说明检查和确认结束。";
                return string.Empty;
            }
        }
    }
}
