/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  AttUsageConfigDrawer.cs
 * author:    Solotopia
 * created:   2026/12/15
 * descrip:   在广告隐私授权配置中编辑 iOS 默认说明及翻译
 ***************************************************************/

using System;
using NovaFramework.Runtime;
using NovaFramework.Editor;
using NovaFramework.SDK.AdPrivacy.Runtime;
using UnityEditor;
using UnityEngine;

namespace NovaFramework.SDK.AdPrivacy.Editor
{
    /// <summary>
    /// 由 SDK 配置页绘制广告隐私授权下的 ATT 字段，保存、同组同步和导出沿用 SDK 配置链路。
    /// </summary>
    [CustomPropertyDrawer(typeof(AttUsageConfig))]
    internal sealed class AttUsageConfigDrawer : PropertyDrawer
    {
        /// <summary>
        /// 标题、两个开关各占一行，底部另预留三行提示。
        /// </summary>
        private const int c_FixedRows = 6;

        /// <summary>
        /// 各行使用同一行高和间距，开关切换时保持布局稳定。
        /// </summary>
        private static float RowStep => EditorGUIUtility.singleLineHeight + EditorGUIUtility.standardVerticalSpacing;

        /// <summary>
        /// 根据配置窗口选中的平台判断可见性，独立于当前 Unity 构建目标。
        /// </summary>
        /// <param name="property">广告隐私授权中的 ATT 子配置。</param>
        /// <returns>选中 iOS 配置时显示。</returns>
        internal static bool IsIosEntry(SerializedProperty property)
        {
            // ConfigMaster 以每个 SDK 分组所属的行确定平台，ConfigRuntime 则使用顶层平台字段。
            int index = property.propertyPath.LastIndexOf(".SDKConfigsByMode.", StringComparison.Ordinal);
            // 读取枚举实际值，避免枚举排序变化后显示到其他平台。
            var platform = property.serializedObject.FindProperty(index < 0
                ? "Platform" : property.propertyPath.Substring(0, index) + ".Platform");
            return platform != null && platform.intValue == (int)PlatformType.iOS;
        }

        /// <summary>
        /// 检查已有翻译。项目仅填写部分语言时，其余空行仍表示不生成对应语言。
        /// </summary>
        /// <param name="property">当前插件工作副本的 ATT 字段。</param>
        /// <returns>八种语言都未填写时才使用整套参考说明。</returns>
        internal static bool NeedsExamples(SerializedProperty property)
        {
            foreach (var language in AttLocalizationSettings.Languages)
                if (!string.IsNullOrWhiteSpace(property.FindPropertyRelative(language.Field).stringValue)) return false;
            return true;
        }

        /// <summary>
        /// 首次勾选时才写入参考文案。已有翻译及默认说明保持原样。
        /// </summary>
        /// <param name="property">当前插件工作副本的 ATT 字段。</param>
        internal static void InitializeTranslations(SerializedProperty property)
        {
            if (!NeedsExamples(property)) return;
            foreach (var language in AttLocalizationSettings.Languages)
                property.FindPropertyRelative(language.Field).stringValue = language.Example;
        }

        /// <summary>
        /// 始终为全部语言保留固定高度，非 iOS 配置不显示该区域。
        /// </summary>
        /// <param name="property">当前插件工作副本的 ATT 字段。</param>
        /// <param name="label">宿主提供的小节标题。</param>
        /// <returns>当前属性占用的垂直空间。</returns>
        public override float GetPropertyHeight(SerializedProperty property, GUIContent label)
        {
            return IsIosEntry(property) ? (c_FixedRows + 2 * (1 + AttLocalizationSettings.Languages.Length)) * RowStep : 0f;
        }

        /// <summary>
        /// 默认说明和本地化分别控制。所有语言行始终可见，仅在开启本地化时允许编辑。
        /// </summary>
        /// <param name="position">配置窗口分配的绘制区域。</param>
        /// <param name="property">当前插件工作副本的 ATT 字段。</param>
        /// <param name="label">广告隐私配置声明的中文标题。</param>
        public override void OnGUI(Rect position, SerializedProperty property, GUIContent label)
        {
            if (!IsIosEntry(property)) return;
            EditorGUI.BeginProperty(position, label, property);
            try
            {
                // 直接使用宿主提供的区域，所有说明的文本列保持左对齐。
                Rect row = EditorGUI.IndentedRect(position);
                row.height = EditorGUIUtility.singleLineHeight;
                EditorUtil.Draw.Label(row, label.text, EditorStyles.boldLabel);
                row.y += RowStep;

                // 覆盖开关只管理主应用的默认文案，不删除项目之前填写的文字。
                var reference = property.FindPropertyRelative(nameof(AttUsageConfig.UseReferenceDescription));
                // 面向项目组展示正向的覆盖开关，存储仍沿用旧版参考说明标记。
                bool custom = GUI.Toggle(row, !reference.boolValue, "覆盖默认用户跟踪用途说明");
                if (custom == reference.boolValue) reference.boolValue = !custom;
                row.y += RowStep;
                // 默认文案与本地化开关独立，覆盖为空时提示项目检查已有的主应用说明。
                var description = property.FindPropertyRelative(nameof(AttUsageConfig.DefaultDescription));
                DrawDescription(ref row, "ATT 默认用途说明", description, custom, AttLocalizationSettings.ReferenceDescription);

                // 本地化开关只控制翻译的编辑和构建，浏览未启用的参考文案不会修改配置。
                var enabled = property.FindPropertyRelative(nameof(AttUsageConfig.Enabled));
                // 仅当用户首次勾选且未保存任何翻译时填充模板。
                bool selected = GUI.Toggle(row, enabled.boolValue, "本地化用户跟踪用途说明");
                if (selected != enabled.boolValue)
                {
                    if (selected) InitializeTranslations(property);
                    enabled.boolValue = selected;
                }
                row.y += RowStep;
                // 已配置某种翻译时保留其他语言的空值，以便准确预览下次开启时的内容。
                bool previewExamples = !selected && NeedsExamples(property);
                foreach (var language in AttLocalizationSettings.Languages)
                {
                    // 按语言固定字段取值，避免排序调整后错配。
                    var field = property.FindPropertyRelative(language.Field);
                    DrawDescription(ref row, $"{language.Label} ({language.Code})", field, selected,
                        previewExamples ? language.Example : field.stringValue);
                }

                row.height = RowStep * 3f - EditorGUIUtility.standardVerticalSpacing;
                if (selected && NeedsExamples(property))
                    EditorUtil.Draw.HelpBox(row, MessageType.Warning, "本地化已开启，请至少填写一种语言或关闭本地化。");
                else if (custom && string.IsNullOrWhiteSpace(description.stringValue))
                    EditorUtil.Draw.HelpBox(row, MessageType.Warning, "默认用途说明为空。构建时会检查应用已有说明及已启用的英语翻译，均为空将停止构建。可取消覆盖以使用参考文案。");
                else
                    EditorUtil.Draw.HelpBox(row, MessageType.Info, "请按实际用途核对文案。留空的语言不生成翻译。已有 InfoPlist.strings 时，请勿重复生成同一语言。");
            }
            finally
            {
                EditorGUI.EndProperty();
            }
        }

        /// <summary>
        /// 左列展示语言或用途，右列自动换行，悬停可查看完整说明。
        /// </summary>
        /// <param name="row">当前行，绘制后推进至下一行。</param>
        /// <param name="title">用途或语言名称。</param>
        /// <param name="field">项目实际保存的文字。</param>
        /// <param name="editable">当前行是否允许编辑。</param>
        /// <param name="preview">未开启时要展示的只读内容。</param>
        private static void DrawDescription(ref Rect row, string title, SerializedProperty field, bool editable, string preview)
        {
            // 保留足够的语言标签宽度，较宽的窗口将更多空间交给长文案。
            float labelWidth = Mathf.Min(row.width * 0.5f, Mathf.Clamp(row.width * 0.36f, 158f, 265f));
            // 不依赖外层配置窗口的标签宽度，确保每行两列不重叠。
            Rect textRect = new(row.x + labelWidth, row.y, row.width - labelWidth, 2f * RowStep - EditorGUIUtility.standardVerticalSpacing);
            using (new EditorGUI.DisabledScope(!editable))
            {
                GUI.Label(new Rect(row.x, row.y, labelWidth, row.height), new GUIContent(title, editable ? field.stringValue : preview));
                if (editable)
                {
                    // 固定区域使用可换行的多行输入，变更由外层 Config 窗口统一保存。
                    EditorGUI.BeginChangeCheck();
                    // 未编辑时不将参考值回写到项目配置。
                    string text = EditorGUI.TextArea(textRect, field.stringValue, EditorStyles.textArea);
                    if (EditorGUI.EndChangeCheck()) field.stringValue = text;
                }
                else GUI.Label(textRect, new GUIContent(preview, preview), EditorStyles.wordWrappedLabel);
            }
            row.y += RowStep * 2f;
        }
    }
}
