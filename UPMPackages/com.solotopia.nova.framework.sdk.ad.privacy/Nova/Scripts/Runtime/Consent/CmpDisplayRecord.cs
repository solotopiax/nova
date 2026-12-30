/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  CmpDisplayRecord.cs
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   记录本次安装是否已使用业务预弹机会
 ***************************************************************/

using System;
using NovaFramework.Runtime;

namespace NovaFramework.SDK.AdPrivacy.Runtime
{
    /// <summary>
    /// 应用安装级 CMP 记录，只由 Unity 主线程访问。
    /// </summary>
    internal sealed class CmpDisplayRecord
    {
        /// <summary>
        /// Nova Persist 中存放安装级 CMP 记录的分类，沿用此值以读取旧版本记录。
        /// </summary>
        private const string c_Category = "AdPrivacyCMP";

        /// <summary>
        /// 共享展示状态的持久化条目，供业务预弹框和 GDPR 表单共同使用。
        /// </summary>
        private const string c_Entry = "PrePromptState";

        /// <summary>
        /// 内存中的展示状态是否仍需提交到存储。
        /// </summary>
        private bool m_Dirty;

        /// <summary>
        /// 是否已读取或保存安装级展示记录。
        /// </summary>
        private bool m_Loaded;

        /// <summary>
        /// 本次流程读到的记录。读失败时保守避免重复显示业务界面。
        /// </summary>
        public PrePromptDisplayState State { get; private set; } = PrePromptDisplayState.Consumed;

        /// <summary>
        /// 读取应用级记录。旧包和从未展示的安装默认没有消耗预弹机会。
        /// </summary>
        public void Load()
        {
            if (m_Loaded) return;
            try
            {
                // 只读取展示记录，授权结果由本轮原生流程决定。
                string value = Nova.Persist.ReadFileFragmentString(c_Category, c_Entry, "");
                if (!m_Dirty)
                {
                    State = value switch
                    {
                        "" => PrePromptDisplayState.Available,
                        "0" => PrePromptDisplayState.Available,
                        "1" => PrePromptDisplayState.UmpPresentationPending,
                        _ => PrePromptDisplayState.Consumed,
                    };
                }
                m_Loaded = true;
            }
            catch (Exception)
            {
                Log.Warning(LogTag.AD, "广告隐私暂时无法读取 CMP 记录。");
            }
        }

        /// <summary>
        /// 更新内存状态并立即提交。成功以存储返回值为准。
        /// </summary>
        /// <param name="state">业务弹窗和 UMP 流程要共同持有的最新展示状态。</param>
        public void Set(PrePromptDisplayState state)
        {
            if (m_Loaded && State == state && !m_Dirty) return;
            State = state;
            m_Dirty = true;
            Flush();
        }

        /// <summary>
        /// 再次提交先前失败的展示记录。
        /// </summary>
        public void Flush()
        {
            if (!m_Dirty) return;
            try
            {
                if (Nova.Persist.SaveFileFragmentString(c_Category, c_Entry, ((int)State).ToString(System.Globalization.CultureInfo.InvariantCulture)))
                {
                    m_Dirty = false;
                    m_Loaded = true;
                    return;
                }
            }
            catch (Exception)
            {
                // 存储异常走与返回 false 相同的恢复路径。
            }
            Log.Warning(LogTag.AD, "广告隐私展示记录尚未落盘，将在恢复前台或释放时重试。");
        }
    }
}
