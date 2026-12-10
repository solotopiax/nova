/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  DemoRankDimensionRow.cs
 * author:    leiqiu
 * created:   2026/12/02
 * descrip:   排行榜示例的通用维度输入行
 ***************************************************************/

using NovaFramework.Kit.Network.GameRank.Runtime;
using TMPro;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UI;

namespace NovaFramework.Kit.Network.GameRank.Samples.Runtime
{
    /// <summary>
    /// 编辑一组通用维度的 Key 和 Value。
    /// </summary>
    internal sealed class DemoRankDimensionRow : MonoBehaviour
    {
        /// <summary>
        /// 填写通用维度的名称。
        /// </summary>

        [SerializeField] private TMP_InputField m_KeyInput;

        /// <summary>
        /// 填写通用维度的取值。
        /// </summary>

        [SerializeField] private TMP_InputField m_ValueInput;

        /// <summary>
        /// 触发新增维度或移除本行。
        /// </summary>

        [SerializeField] private Button m_ActionButton;

        /// <summary>
        /// 显示当前按钮的新增或删除操作名称。
        /// </summary>

        [SerializeField] private TMP_Text m_ActionLabel;

        /// <summary>
        /// 首行用于新增维度，其余行用于删除本行。
        /// </summary>
        internal Button ActionButton => m_ActionButton;

        /// <summary>
        /// 复制首行后清空输入，将新增按钮换为移除本行。
        /// </summary>
        /// <param name="remove">删除本行的按钮回调。</param>
        internal void ConfigureExtraRow(UnityAction remove)
        {
            m_KeyInput.SetTextWithoutNotify(string.Empty);
            m_ValueInput.SetTextWithoutNotify(string.Empty);
            m_ActionLabel.text = "删除";
            m_ActionButton.onClick.AddListener(remove);
        }

        /// <summary>
        /// 读取本行填写的维度。整行留空时省略该维度。
        /// </summary>
        /// <returns>本行填写的维度，整行留空时返回 null。</returns>
        internal PbRankDimension ReadDimension()
        {
            string key = m_KeyInput.text.Trim();
            string value = m_ValueInput.text.Trim();
            if (key.Length == 0 && value.Length == 0)
            {
                return null;
            }

            return new PbRankDimension
            {
                Key = key,
                Value = value,
            };
        }
    }
}
