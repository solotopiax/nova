/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AdPrivacyFieldDrawer.cs
 * author:    Solotopia
 * created:   2026/12/17
 * descrip:   显示预弹框选项之间的依赖并校验协议网址
 ***************************************************************/

using NovaFramework.Editor;
using NovaFramework.SDK.AdPrivacy.Runtime;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Editor
{
    /// <summary>
    /// 在 Nova 配置窗口的原有字段上绘制联动状态和输入提示。
    /// </summary>
    [CustomPropertyDrawer(typeof(AdPrivacyFieldAttribute))]
    internal sealed class AdPrivacyFieldDrawer : PropertyDrawer
    {
        /// <summary>
        /// 判断是否允许编辑子选项，只读时不改写用户保留的选择。
        /// </summary>
        /// <param name="property">本行的序列化属性。</param>
        /// <param name="toggle">控制本行的同级开关。</param>
        /// <returns>没有指定控制开关或开关已开启时允许编辑。</returns>
        internal static bool IsEditable(SerializedProperty property, string toggle)
        {
            if (string.IsNullOrEmpty(toggle)) return true;
            // 只读取当前 SDK 所在配置格，避免串用其他渠道的控制值。
            string path = property.propertyPath;
            return property.serializedObject.FindProperty(path.Substring(0, path.LastIndexOf('.') + 1) + toggle)?.boolValue == true;
        }

        /// <summary>
        /// 校验实际 Resources 资源，空路径与启动时一样使用包内预制体。
        /// </summary>
        /// <param name="value">项目配置的资源路径。</param>
        /// <returns>显示给项目组的错误详情，空值表示可用。</returns>
        internal static string GetPrefabWarning(string value)
        {
            string path = string.IsNullOrWhiteSpace(value) ? AdPrivacyPrompt.PrefabKey : value.Trim();
            if (path.StartsWith("/") || path.EndsWith("/") || path.Contains('\\') || path.Contains(":") ||
                path.StartsWith("Assets/") || path.StartsWith("Resources/") || path.Contains("/Resources/") ||
                path.Contains("//") || path.Contains("../") || path.Contains("./") ||
                path.EndsWith(".prefab", System.StringComparison.OrdinalIgnoreCase))
                return "请填写 Resources 下的相对路径，例如 Privacy/MyPanel，不含扩展名。";

            string error = AdPrivacyPrompt.CheckPrefab(path, out var prefab);
            if (error != null) return error;
            return AssetDatabase.GetAssetPath(prefab).Contains("/Editor/") ? "请将预制体移出 Editor 目录。" : null;
        }

        /// <summary>
        /// 路径与协议网址分别检查，关闭业务提示后不加载预制体。
        /// </summary>
        /// <param name="property">当前绘制的配置项。</param>
        /// <returns>应显示的警告内容，没有问题时为空。</returns>
        private static string GetWarning(SerializedProperty property)
        {
            if (property.propertyType != SerializedPropertyType.String) return null;
            if (property.name == "m_PrePromptPrefab")
                return IsEditable(property, "m_ShowPrePrompt") ? GetPrefabWarning(property.stringValue) : null;
            return string.IsNullOrEmpty(AdPrivacyPluginConfig.GetWebUrl(property.stringValue))
                ? "请填写完整的 HTTP 或 HTTPS 网址，否则业务预弹框无法打开这份协议。" : null;
        }

        /// <summary>
        /// 判断是否需要为当前字段预留警告区域。
        /// </summary>
        /// <param name="property">配置面板当前字段。</param>
        /// <returns>需要显示警告时为真。</returns>
        internal static bool NeedsWarning(SerializedProperty property) => GetWarning(property) != null;

        /// <summary>
        /// 无效地址额外保留两行警告区域。
        /// </summary>
        /// <param name="property">本次绘制的字段。</param>
        /// <param name="label">配置页提供的字段标签。</param>
        /// <returns>完整字段高度。</returns>
        public override float GetPropertyHeight(SerializedProperty property, GUIContent label)
            => NeedsWarning(property)
                ? EditorGUIUtility.singleLineHeight * 3f + EditorGUIUtility.standardVerticalSpacing
                : EditorGUIUtility.singleLineHeight;

        /// <summary>
        /// 总开关关闭时灰显路径及 GDPR 选项，输入格式错误时提供提示。
        /// </summary>
        /// <param name="position">配置窗口分配的绘制区域。</param>
        /// <param name="property">配置中的原始字段。</param>
        /// <param name="label">项目组可见的中文名称。</param>
        public override void OnGUI(Rect position, SerializedProperty property, GUIContent label)
        {
            // 使用宿主绘制的实际高度，编辑输入时下一帧再调整警告区域。
            float height = position.height;
            position.height = EditorGUIUtility.singleLineHeight;
            using (new EditorGUI.DisabledScope(!IsEditable(property, ((AdPrivacyFieldAttribute)attribute).Toggle)))
                EditorUtil.Draw.PropertyField(position, property, label.text);

            if (height <= position.height) return;
            string warning = GetWarning(property);
            if (warning == null) return;
            position.y += position.height + EditorGUIUtility.standardVerticalSpacing;
            position.height *= 2f;
            EditorUtil.Draw.HelpBox(position, MessageType.Warning, warning);
        }
    }
}
