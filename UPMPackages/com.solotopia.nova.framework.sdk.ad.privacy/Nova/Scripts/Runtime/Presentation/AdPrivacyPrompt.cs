/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPrompt.cs
 * author:    Solotopia
 * created:   2026/12/14
 * descrip:   按广告隐私配置加载和回收独立预弹框
 ***************************************************************/

using System;
using System.Threading;
using Cysharp.Threading.Tasks;
using NovaFramework.Runtime;
using UnityEngine;
using UnityEngine.EventSystems;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 由插件持有的启动预弹框，移动端和编辑器共用同一份 Resources 路径。
    /// </summary>
    internal sealed class AdPrivacyPrompt
    {
        /// <summary>
        /// 包内独立的默认中文面板资源键。
        /// </summary>
        internal const string PrefabKey = "NovaAdPrivacy/AdPrivacyPrePromptView";

        /// <summary>
        /// 本轮插件配置，提供经过验证的协议地址。
        /// </summary>
        private readonly AdPrivacyPluginConfig m_Config;

        /// <summary>
        /// 在初始化时保存配置，等确实需要展示时再访问资源。
        /// </summary>
        /// <param name="config">正式配置中的预制体路径和协议地址。</param>
        internal AdPrivacyPrompt(AdPrivacyPluginConfig config) => m_Config = config;

#if UNITY_EDITOR
        /// <summary>
        /// 沿用旧版编辑器存档分类，已看过预览的工程升级后不重复展示。
        /// </summary>
        private const string c_PreviewCategory = "AdDemoEditorPreview";

        /// <summary>
        /// 默认页与自定义页共用的预览记录，独立于移动端 CMP 存档。
        /// </summary>
        private const string c_PreviewEntry = "PrivacyPromptShown";

        /// <summary>
        /// 本轮 Play 已实际显示过预览，存储不可写时也不重复弹出。
        /// </summary>
        private static bool s_PreviewShown;

        /// <summary>
        /// 即使禁用域重载，也从本次 Play 的本地记录重新判断。
        /// </summary>
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void ResetPreview() => s_PreviewShown = false;

        /// <summary>
        /// 仅在编辑器首次展示时预览项目选定的页面，不修改真实广告许可。
        /// </summary>
        /// <param name="ct">当前插件的生命周期。</param>
        /// <returns>跳过预览或确认关闭时完成的任务。</returns>
        internal async UniTask PreviewOnceAsync(CancellationToken ct)
        {
            try
            {
                if (s_PreviewShown || Nova.Persist.ReadFileFragmentString(c_PreviewCategory, c_PreviewEntry) == "1") return;
                await ShowAsync(RecordPreview, ct);
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                // 停止运行时由插件统一回收预览。
            }
            catch (Exception ex)
            {
                Log.Warning(LogTag.AD, $"无法预览广告隐私预弹框。{ex.Message}");
            }
        }

        /// <summary>
        /// 在面板可见后立即保存，强退或停止运行也沿用这次展示。
        /// </summary>
        private static void RecordPreview()
        {
            s_PreviewShown = true;
            try
            {
                if (Nova.Persist.SaveFileFragmentString(c_PreviewCategory, c_PreviewEntry, "1")) return;
            }
            catch (Exception ex)
            {
                Log.Warning(LogTag.AD, $"广告隐私预览记录写入失败：{ex.Message}");
                return;
            }
            Log.Warning(LogTag.AD, "广告隐私预览记录未保存，下次运行可能再次显示。");
        }
#endif

        /// <summary>
        /// 通过实际启动入口查找预制体，校验组件与交互绑定。配置检查不能临时创建场景对象。
        /// </summary>
        /// <param name="path">已经规范化的 Resources 相对路径。</param>
        /// <param name="prefab">已加载的资源，失败时可能为空。</param>
        /// <returns>资源错误详情，空值表示可以实例化。</returns>
        internal static string CheckPrefab(string path, out AdPrivacyPrePromptView prefab)
        {
            var asset = Resources.Load<GameObject>(path);
            prefab = asset != null ? asset.GetComponent<AdPrivacyPrePromptView>() : null;
            if (asset == null) return "找不到预制体，请核对 Resources 下的路径。";
            return prefab == null ? "请在预制体根节点添加 AdPrivacyPrePromptView。" : prefab.GetSetupError();
        }

        /// <summary>
        /// 打开本次选定的业务界面，只有用户明确继续且实例关闭后才返回成功。
        /// </summary>
        /// <param name="shown">实际展示时写入预览或 CMP 记录。</param>
        /// <param name="ct">当前插件的生命周期。</param>
        /// <returns>界面完成交互并已收起时完成的任务。</returns>
        internal async UniTask ShowAsync(Action shown, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            // 由启动场景提供输入系统，不能依赖业务 UI 表加载。
            var events = EventSystem.current;
            if (events == null) throw new InvalidOperationException("广告隐私面板需要可用的 EventSystem。");
            // 配置错误时不替换为其他协议页，也不写入首次展示记录。
            string path = m_Config.PrePromptPrefab;
            string error = CheckPrefab(path, out var prefab);
            if (error != null) throw new InvalidOperationException($"Resources/{path} 无法展示。{error}");
            // 保存打开弹框之前的选中对象。
            var previous = events.currentSelectedGameObject;
            // 此实例由隐私包创建并在退出时统一销毁。
            var instance = UnityEngine.Object.Instantiate(prefab);
            try
            {
                // 资源加载与授权并行。切换业务场景时保留正在阅读的预弹框，最终由插件回收。
                UnityEngine.Object.DontDestroyOnLoad(instance.gameObject);
                // 覆盖启动画布，避免继续按钮被后打开的首页挡住。
                var canvas = instance.GetComponent<Canvas>();
                canvas.overrideSorting = true;
                canvas.sortingOrder = short.MaxValue;
                await instance.WaitForContinueAsync(m_Config, shown, ct);
            }
            finally
            {
                if (instance != null)
                {
                    // 先记录关闭前焦点，禁用对象后事件系统可能清除选择。
                    var selected = events != null ? events.currentSelectedGameObject : null;
                    // 仅当弹框仍持有焦点时才恢复前一个选中对象。
                    bool restore = selected != null && selected.transform.IsChildOf(instance.transform);
                    instance.gameObject.SetActive(false);
                    UnityEngine.Object.Destroy(instance.gameObject);
                    if (restore && EventSystem.current == events)
                        events.SetSelectedGameObject(previous != null && previous.activeInHierarchy ? previous : null);
                }
            }
        }
    }
}
