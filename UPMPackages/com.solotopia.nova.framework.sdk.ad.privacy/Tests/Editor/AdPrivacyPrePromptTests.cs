/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyPrePromptTests.cs
 * author:    Solotopia
 * created:   2026/12/14
 * descrip:   校验内置面板的正式绑定和业务页关闭行为
 ***************************************************************/

using System;
using System.Collections;
using System.Linq;
using System.Threading;
using Cysharp.Threading.Tasks;
using NUnit.Framework;
using TMPro;
using UnityEditor;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.UI;

namespace NovaFramework.SDK.AdPrivacy.Tests.Editor
{
    using Runtime;

    /// <summary>
    /// 验证项目仅安装隐私包时仍能读取中文面板，继续按钮与协议正文可用。
    /// </summary>
    public sealed class AdPrivacyPrePromptTests
    {
        /// <summary>
        /// 使用随包预制体的真实缩放和面板设置验证横屏、竖屏、平板和不对称安全区。
        /// </summary>
        /// <param name="width">目标屏幕宽度。</param>
        /// <param name="height">目标屏幕高度。</param>
        /// <param name="left">安全区左侧避让像素。</param>
        /// <param name="bottom">安全区底部避让像素。</param>
        [TestCase(768, 1666, 0, 0)]
        [TestCase(2520, 1080, 120, 70)]
        [TestCase(1920, 1080, 0, 0)]
        [TestCase(1080, 2400, 0, 120)]
        [TestCase(2048, 1536, 0, 40)]
        [TestCase(2520, 1080, 160, 200)]
        public void DefaultPanelFitsSafeArea(int width, int height, int left, int bottom)
        {
            // 直接读取交付预制体，避免测试与实际布局配置漂移。
            var prefab = Resources.Load<AdPrivacyPrePromptView>(AdPrivacyPrompt.PrefabKey);
            // 仅内置页使用独立缩放。
            var scaler = prefab.GetComponent<CanvasScaler>();
            Assert.That(scaler.screenMatchMode, Is.EqualTo(CanvasScaler.ScreenMatchMode.Expand));
            Assert.That(scaler.uiScaleMode, Is.EqualTo(CanvasScaler.ScaleMode.ScaleWithScreenSize));
            // 子面板的锚点原点必须与缩放中心重合。
            var panel = (RectTransform)new SerializedObject(prefab).FindProperty("m_DefaultContentRoot").objectReferenceValue;
            Assert.That(panel.parent, Is.EqualTo(prefab.transform));
            Assert.That(panel.anchoredPosition, Is.EqualTo(Vector2.zero));
            Assert.That(panel.pivot, Is.EqualTo(Vector2.one * 0.5f));
            // 模拟系统安全区与 CanvasScaler 的 Expand 换算。
            var screen = new Vector2(width, height);
            // 保留非对称区域验证偏移。
            var safe = new Rect(left, bottom, width - left, height - bottom);
            // 逻辑画布的单位像素比例。
            float factor = Mathf.Min(width / scaler.referenceResolution.x, height / scaler.referenceResolution.y);
            // 使用实际交互组件的布局逻辑。
            var layout = AdPrivacyPrePromptView.CalculateLayout(screen, safe, screen / factor, panel.rect.size);
            // 比较显示区域四边和安全区。
            Vector2 half = panel.rect.size * (layout.scale * factor * 0.5f);
            // 还原面板中心的屏幕像素位置。
            Vector2 center = layout.anchor * screen;
            Assert.That(center.x - half.x, Is.GreaterThanOrEqualTo(safe.xMin));
            Assert.That(center.y - half.y, Is.GreaterThanOrEqualTo(safe.yMin));
            Assert.That(center.x + half.x, Is.LessThanOrEqualTo(safe.xMax));
            Assert.That(center.y + half.y, Is.LessThanOrEqualTo(safe.yMax));
        }

        /// <summary>
        /// 默认预制体及其字体不能反向依赖任何演示资源。
        /// </summary>
        [Test]
        public void DefaultPrefabHasBoundViewAndIndependentChineseGlyphs()
        {
            // 按正式资源键读取交付的预制体。
            var prefab = Resources.Load<AdPrivacyPrePromptView>(AdPrivacyPrompt.PrefabKey);
            Assert.That(prefab, Is.Not.Null);
            // 包内资源必须能脱离示例工程单独加载。
            string path = AssetDatabase.GetAssetPath(prefab);
            Assert.That(path, Does.StartWith("Packages/com.solotopia.nova.framework.sdk.ad.privacy/"));
            foreach (var dependency in AssetDatabase.GetDependencies(path))
                Assert.That(dependency, Does.Not.StartWith("Assets/Samples/"));
            // 从预制体的正式序列化引用检查按钮和正文。
            var bindings = new SerializedObject(prefab);
            Assert.That(bindings.FindProperty("m_ContinueButton").objectReferenceValue, Is.TypeOf<Button>());
            // 正文中两份协议的标题必须与自动链接规则一致。
            var content = bindings.FindProperty("m_Content").objectReferenceValue as TMP_Text;
            Assert.That(content, Is.Not.Null);
            Assert.That(content.text, Does.Contain("《用户协议》").And.Contain("《隐私政策》"));
            foreach (var label in prefab.GetComponentsInChildren<TMP_Text>(true))
                foreach (char character in label.text + "_")
                    Assert.That(label.font.HasCharacter(character), Is.True, $"缺少默认面板字形 {character}");
            Assert.That(prefab.GetComponent<Canvas>().sortingOrder, Is.Zero);
        }

        /// <summary>
        /// 使用默认资源的临时副本验证构建检查可以定位自定义绑定错误，不写入资源。
        /// </summary>
        [Test]
        public void InvalidCustomPanelReportsTheBrokenBinding()
        {
            var panel = UnityEngine.Object.Instantiate(Resources.Load<AdPrivacyPrePromptView>(AdPrivacyPrompt.PrefabKey));
            try
            {
                Assert.That(panel.GetSetupError(), Is.Null);
                var canvas = panel.GetComponent<Canvas>();
                canvas.renderMode = RenderMode.WorldSpace;
                Assert.That(panel.GetSetupError(), Does.Contain("Canvas"));
                canvas.renderMode = RenderMode.ScreenSpaceOverlay;
                var raycaster = panel.GetComponent<GraphicRaycaster>();
                raycaster.enabled = false;
                Assert.That(panel.GetSetupError(), Does.Contain("GraphicRaycaster"));
                raycaster.enabled = true;
                using var fields = new SerializedObject(panel);
                var button = fields.FindProperty("m_ContinueButton");
                fields.FindProperty("m_TermsButton").objectReferenceValue = button.objectReferenceValue;
                fields.ApplyModifiedPropertiesWithoutUndo();
                Assert.That(panel.GetSetupError(), Does.Contain("不同"));
                button.objectReferenceValue = null;
                fields.ApplyModifiedPropertiesWithoutUndo();
                Assert.That(panel.GetSetupError(), Does.Contain("继续按钮"));
            }
            finally
            {
                UnityEngine.Object.DestroyImmediate(panel.gameObject);
            }
        }

        /// <summary>
        /// 在真实组件上验证提前取消不会消耗展示，明确点击才能正常结束，隐藏只会中断。
        /// </summary>
        [UnityTest]
        public IEnumerator ConfirmationIsRequiredAndCancellationBeforeVisibilityIsNotRecorded()
        {
            // 只允许测试运行器的空场景进入播放模式。
            var scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            Assert.That(scene.path, Is.Empty, "只在测试运行器的临时场景中验证渲染。");
            Assert.That(scene.GetRootGameObjects().All(root => root.name == "Main Camera" &&
                root.transform.childCount == 0 && root.GetComponents<MonoBehaviour>().Length == 0), Is.True);
            yield return new EnterPlayMode();
            // 保存进入验证前的后台运行设置，结束后恢复。
            bool previousBackground = Application.runInBackground;
            Application.runInBackground = true;
            // 模拟启动场景只有输入系统、尚未加载 UI 表的阶段。
            var input = new GameObject("PrePromptTestInput", typeof(UnityEngine.EventSystems.EventSystem));
            // 实例化随包控件验证其实际生命周期。
            var view = UnityEngine.Object.Instantiate(Resources.Load<AdPrivacyPrePromptView>(AdPrivacyPrompt.PrefabKey));
            // 退出验证时取消尚未结束的界面等待。
            using var lifetime = new CancellationTokenSource();
            try
            {
                // 记录真实可见回调次数。
                int shown = 0;
                // 使用默认配置验证没有自定义网址时的操作。
                var config = new AdPrivacyPluginConfig();
                // 以绑定按钮的点击事件模拟玩家确认。
                var button = view.GetComponentInChildren<Button>();
                // 单独控制首帧展示前的取消。
                using var cancel = new CancellationTokenSource();
                // 取消的尝试不得报告面板已展示。
                var cancelled = view.WaitForContinueAsync(config, () => shown++, cancel.Token);
                cancel.Cancel();
                yield return null;
                Assert.Catch<OperationCanceledException>(() => cancelled.GetAwaiter().GetResult());
                Assert.That(shown, Is.Zero);

                // 正常展示后等待明确点击。
                var first = view.WaitForContinueAsync(config, () => shown++, lifetime.Token);
                for (int frame = 0; frame < 10 && shown == 0 && !first.Status.IsCompleted(); frame++) yield return null;
                if (first.Status.IsCompleted()) first.GetAwaiter().GetResult();
                Assert.That(shown, Is.EqualTo(1));
                button.onClick.Invoke();
                for (int frame = 0; frame < 10 && !first.Status.IsCompleted(); frame++) yield return null;
                first.GetAwaiter().GetResult();

                // 再次使用同一个组件模拟意外隐藏。
                var second = view.WaitForContinueAsync(config, () => shown++, lifetime.Token);
                for (int frame = 0; frame < 10 && shown == 1 && !second.Status.IsCompleted(); frame++) yield return null;
                if (second.Status.IsCompleted()) second.GetAwaiter().GetResult();
                Assert.That(shown, Is.EqualTo(2));
                view.gameObject.SetActive(false);
                for (int frame = 0; frame < 10 && !second.Status.IsCompleted(); frame++) yield return null;
                Assert.Catch<OperationCanceledException>(() => second.GetAwaiter().GetResult());

                // 配置指定了不存在的路径时不回落到其他内容，且不应报告可见。
                var missing = JsonUtility.FromJson<AdPrivacyPluginConfig>("{\"m_PrePromptPrefab\":\"Missing/StudioPanel\"}");
                // 使用实际资源加载入口核对路径错误。
                var failed = new AdPrivacyPrompt(missing).ShowAsync(() => shown++, lifetime.Token);
                Assert.That(Assert.Throws<InvalidOperationException>(() => failed.GetAwaiter().GetResult()).Message, Does.Contain("Missing/StudioPanel"));
                Assert.That(shown, Is.EqualTo(2));

                // 没有业务页面和注册调用时仍可创建启动覆盖层。
                var overlay = new AdPrivacyPrompt(config).ShowAsync(() => shown++, lifetime.Token);
                for (int frame = 0; frame < 10 && shown == 2 && !overlay.Status.IsCompleted(); frame++) yield return null;
                if (overlay.Status.IsCompleted()) overlay.GetAwaiter().GetResult();
                Assert.That(shown, Is.EqualTo(3));
                // 模拟在加载期间确认继续，检查覆盖层关闭和销毁。
                var panel = UnityEngine.Object.FindAnyObjectByType<AdPrivacyPrePromptView>();
                Assert.That(panel, Is.Not.Null);
                Assert.That(panel.GetComponent<Canvas>().sortingOrder, Is.EqualTo(short.MaxValue));
                panel.GetComponentInChildren<Button>().onClick.Invoke();
                for (int frame = 0; frame < 10 && !overlay.Status.IsCompleted(); frame++) yield return null;
                overlay.GetAwaiter().GetResult();
                yield return null;
                Assert.That(panel == null, Is.True);
            }
            finally
            {
                Application.runInBackground = previousBackground;
                lifetime.Cancel();
                UnityEngine.Object.DestroyImmediate(view.gameObject);
                UnityEngine.Object.DestroyImmediate(input);
            }
        }

        /// <summary>
        /// 发生断言失败时也让测试运行器退出临时场景的播放模式。
        /// </summary>
        [UnityTearDown]
        public IEnumerator ExitPreview()
        {
            if (Application.isPlaying) yield return new ExitPlayMode();
        }
    }
}
