/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MaterialImportWindow.Sources.cs
 * author:    Nova
 * created:   2026/12/10
 * descrip:   在线物料的项目令牌与差异预览会话
 ***************************************************************/

using System;
using System.Threading;
using UnityEditor;
using UnityEngine;
using MaterialService = NovaFramework.Editor.EditorUtil.Config.MaterialService;
using MaterialServiceSettings = NovaFramework.Editor.EditorUtil.Config.MaterialServiceSettings;
using MaterialImportPlan = NovaFramework.Editor.EditorUtil.Config.MaterialImportPlan;

namespace NovaFramework.Editor
{
    internal sealed partial class MaterialImportWindow
    {
        [NonSerialized] private ConfigMasterSO m_OpenedMaster;
        [NonSerialized] private MaterialServiceSettings m_ConnectionSettings;
        [NonSerialized] private EditorUtil.Config.MaterialTokenStore m_Tokens;
        [NonSerialized] private string m_ReadToken, m_SavedToken, m_TokenWarning;
        [NonSerialized] private bool m_ShowToken, m_AutoFetchPaused;
        [NonSerialized] private EditorApplication.CallbackFunction m_PendingSource;
        [NonSerialized] private CancellationTokenSource m_Request;
        [NonSerialized] private MaterialService.Receipt m_Receipt;

        /// <summary>
        /// 每次从 Config 打开都重新绑定目标。关闭、切换及重载时不在窗口序列化数据中保留令牌。
        /// </summary>
        private void BeginSourceSession(ConfigMasterSO master)
        {
            ResetTokenInput();
            m_OpenedMaster = master;
            m_Error = null;
            m_Busy = m_Finished = false;
            m_Receipt = null;
        }

        /// <summary>
        /// 解除当前项目的令牌绑定，清空窗口中的临时输入和显示状态。
        /// </summary>
        private void ResetTokenInput()
        {
            m_ConnectionSettings = null;
            m_Tokens = null;
            m_ReadToken = m_SavedToken = m_TokenWarning = null;
            m_ShowToken = m_AutoFetchPaused = false;
        }

        /// <summary>
        /// 只在打开在线窗口时读取一次。固定本次会话的来源，禁止将已有令牌发送给变更后的地址。
        /// </summary>
        private void RestoreToken(MaterialServiceSettings connection)
        {
            m_ConnectionSettings = connection ?? MaterialServiceSettings.Load();
            m_Tokens = m_ConnectionSettings.TokensFor(m_OpenedMaster);
            if (m_Tokens == null) return;
            try
            {
                (m_SavedToken, m_AutoFetchPaused) = m_Tokens.Read();
                m_ReadToken = m_SavedToken;
            }
            catch (Exception)
            {
                m_TokenWarning = "无法读取当前 ConfigMaster 的项目令牌。可以手动填写后获取物料。";
                return;
            }
            if (string.IsNullOrEmpty(m_ReadToken)) return;
            if (m_AutoFetchPaused)
            {
                m_TokenWarning = "已保存的令牌上次未通过验证。请核对或更换令牌后手动获取。";
                return;
            }
            ReadRemote();
        }

        /// <summary>
        /// 窗口绘制结束后再访问项目令牌文件和网络。重新打开或切换配置时，先前排队的操作失效。
        /// </summary>
        private void QueueSourceAction(Action action)
        {
            ClearComparison();
            m_Busy = true;
            EditorApplication.CallbackFunction pending = null;
            pending = () =>
            {
                EditorApplication.update -= pending;
                if (this == null || m_PendingSource != pending) return;
                m_PendingSource = null;
                m_Busy = false;
                if (!HasSameTarget(m_OpenedMaster)) return;
                try { action(); }
                catch (Exception error) { m_Error = ErrorText(error); }
                Repaint();
            };
            m_PendingSource = pending;
            EditorApplication.update += pending;
        }

        /// <summary>
        /// 输入变化立即废弃旧项目的预览和待执行的确认。验证新令牌之前保留上次可用的凭据。
        /// </summary>
        internal void EditToken(string value)
        {
            string token = value?.Trim() ?? string.Empty;
            if (token == (m_ReadToken ?? string.Empty)) return;
            ClearComparison();
            m_TokenWarning = null;
            m_ReadToken = token;
        }

        /// <summary>
        /// 只删除当前 ConfigMaster 和服务的项目令牌，取消可能迟到的取数结果。
        /// </summary>
        internal void RequestClearToken()
        {
            if (m_ConnectionSettings == null) return;
            QueueSourceAction(() =>
            {
                m_ShowToken = false;
                m_ReadToken = string.Empty;
                m_TokenWarning = null;
                try
                {
                    m_Tokens?.Clear();
                    m_SavedToken = null;
                    m_AutoFetchPaused = false;
                }
                catch (Exception)
                {
                    m_TokenWarning = "项目令牌未能清除，请检查工程目录的写入权限。";
                }
            });
        }

        /// <summary>
        /// 手动获取可用于首次验证、更换令牌和查看后续发布。
        /// </summary>
        internal void RequestLatest()
        {
            if (m_Busy || m_ConnectionSettings == null || string.IsNullOrWhiteSpace(m_ReadToken)) return;
            if (m_ConnectionSettings.Origin == null)
            {
                m_Error = "当前版本尚未接入物料服务，请联系研发。";
                Repaint();
                return;
            }
            QueueSourceAction(ReadRemote);
        }

        /// <summary>
        /// 重新获取或切换目标时，一并废弃旧预览及待执行的确认。
        /// </summary>
        private void ClearComparison()
        {
            CancelRequest();
            ReleasePreview();
            m_Busy = m_Finished = false;
            m_Receipt = null;
            m_Error = null;
        }

        /// <summary>
        /// 结束读取会话，由请求的完成回调释放取消句柄。
        /// </summary>
        private void CancelRequest()
        {
            EditorApplication.update -= m_PendingSource;
            m_PendingSource = null;
            var request = m_Request;
            m_Request = null;
            request?.Cancel();
        }

        /// <summary>
        /// 用户在另一窗口切换目标时，立即使原目标的预览和确认失效。
        /// </summary>
        private void OnInspectorUpdate()
        {
            if (m_Current == null || HasSameTarget(m_Current())) return;
            ClearComparison();
            ResetTokenInput();
            m_Current = null;
            m_Error = "Config 的目标已切换或已关闭，请从目标 ConfigMaster 重新打开导入。";
            Repaint();
        }

        /// <summary>
        /// 核对打开窗口时捕获的资产与 Config 窗口当前绑定的资产。
        /// </summary>
        private bool HasSameTarget(ConfigMasterSO master)
            => master != null && master == m_OpenedMaster && m_Current?.Invoke() == master;

        /// <summary>
        /// 首次填写、清除或更换令牌时提供后台入口。只有用户点击后才打开浏览器。
        /// </summary>
        internal bool ShowTokenGuide => m_ConnectionSettings?.Origin != null && !m_Busy &&
            (string.IsNullOrEmpty(m_ReadToken) || m_ReadToken != m_SavedToken || m_AutoFetchPaused);

        /// <summary>
        /// 明确区分正在编辑的输入和已保存的凭据，避免误以为删空输入框就能移除旧令牌。
        /// </summary>
        private string TokenHint()
        {
            if (m_ConnectionSettings?.Origin == null) return "请使用项目只读令牌。";
            if (string.IsNullOrEmpty(m_ReadToken))
                return m_SavedToken == null ? "验证通过后，令牌将以明文保存在工程私有目录。" : "当前配置仍有已保存的令牌。点击「清除」可停止自动获取。";
            return m_ReadToken == m_SavedToken ? "令牌已保存在工程目录，下次打开自动获取。" : "点击获取最新物料，验证后将令牌以明文保存在工程私有目录。";
        }

        /// <summary>
        /// 项目令牌默认遮挡。两种显示状态使用相同的紧凑宽度，不截断长令牌。
        /// </summary>
        private void DrawSources()
        {
            bool ready = m_ConnectionSettings != null && HasSameTarget(m_OpenedMaster) && m_PendingSource == null;
            using (new EditorGUILayout.HorizontalScope())
            using (new EditorGUI.DisabledScope(!ready))
            {
                EditorGUILayout.PrefixLabel("项目读取令牌");
                var tokenWidth = GUILayout.Width(200f);
                string input = m_ShowToken
                    ? EditorUtil.Draw.TextField(m_ReadToken, false, tokenWidth)
                    : EditorUtil.Draw.PasswordField(m_ReadToken, false, tokenWidth);
                if (ready && input != (m_ReadToken ?? string.Empty))
                {
                    EditToken(input);
                    GUIUtility.ExitGUI();
                }
                EditorUtil.Draw.Button(m_ShowToken ? "隐藏" : "显示", false, () =>
                {
                    GUI.FocusControl(null);
                    m_ShowToken = !m_ShowToken;
                }, GUILayout.Width(48));
                EditorUtil.Draw.DisabledGroup(string.IsNullOrEmpty(m_ReadToken) && m_SavedToken == null && m_TokenWarning == null, () =>
                    EditorUtil.Draw.Button("清除", false, () => { GUI.FocusControl(null); RequestClearToken(); }, GUILayout.Width(48)));
                if (ready && ShowTokenGuide)
                    EditorUtil.Draw.LinkButton(MaterialServiceSettings.ProjectSettingsUrl, "前往后台获取客户端令牌");
                GUILayout.FlexibleSpace();
            }
            using (new EditorGUILayout.HorizontalScope())
            {
                EditorUtil.Draw.DisabledGroup(!ready || m_Busy || string.IsNullOrEmpty(m_ReadToken), () =>
                    EditorUtil.Draw.Button("获取最新物料", false, () => { GUI.FocusControl(null); RequestLatest(); }, GUILayout.Width(138)));
                if (ready && !m_Busy && m_TokenWarning == null) GUILayout.Label(TokenHint(), EditorStyles.miniLabel);
            }
            if (m_TokenWarning != null) EditorGUILayout.HelpBox(m_TokenWarning, MessageType.Warning);
            if (ready && ShowTokenGuide)
                EditorGUILayout.HelpBox("在 Nova Admin 选择对应项目，进入「项目管理 → 项目配置」，复制「客户端令牌」并粘贴到上方输入框，然后点击「获取最新物料」。", MessageType.Info);
            if (m_Receipt != null) EditorGUILayout.LabelField("已发布物料", m_Receipt.Project.Name + " · " + m_Receipt.Project.Id +
                " · " + m_Receipt.PublishedAt.ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss zzz"));
        }

        /// <summary>
        /// 通过服务器鉴权及项目标识校验后才保存。工程目录不可写时仍允许本次查看和手动确认。
        /// </summary>
        private void RememberVerifiedToken(string token)
        {
            try
            {
                if (token != m_SavedToken || m_AutoFetchPaused) m_Tokens.Save(token);
                m_SavedToken = token;
                m_AutoFetchPaused = false;
                m_TokenWarning = null;
            }
            catch (Exception)
            {
                m_TokenWarning = "令牌已验证，但未能写入工程目录。本次可继续导入，请检查目录写入权限。";
            }
        }

        /// <summary>
        /// 自动及手动使用同一条获取路径。仅当前会话的有效响应可以更新凭据或生成差异。
        /// </summary>
        private async void ReadRemote()
        {
            var master = m_OpenedMaster;
            var token = m_ReadToken;
            if (!HasSameTarget(master) || string.IsNullOrEmpty(token)) return;
            var request = new CancellationTokenSource();
            m_Request = request;
            m_Busy = true;
            m_ShowToken = false;
            m_TokenWarning = null;
            try
            {
                var receipt = await MaterialService.LatestAsync(m_ConnectionSettings.Origin, token, request.Token,
                    m_ConnectionSettings.CertificateSha256);
                if (this == null || m_Request != request || !HasSameTarget(master)) return;
                MaterialService.VerifyTarget(master, receipt);
                RememberVerifiedToken(token);
                m_Plan = MaterialImportPlan.PreviewOnline(master, receipt.Materials, m_Coordinate());
                receipt.Materials = null;
                m_Receipt = receipt;
                ShowPlan();
            }
            catch (Exception error)
            {
                if (this == null || m_Request != request || !HasSameTarget(master)) return;
                ReleasePreview();
                m_Receipt = null;
                m_Error = ErrorText(error);
                if (error is MaterialService.TokenRejectedException && token == m_SavedToken)
                {
                    m_AutoFetchPaused = true;
                    try
                    {
                        m_Tokens.PauseAutoFetch(token);
                        m_TokenWarning = "已暂停自动获取。请核对令牌后手动获取。";
                    }
                    catch (Exception)
                    {
                        m_TokenWarning = "未能在工程目录保存暂停状态，请核对项目令牌和目录权限。";
                    }
                }
            }
            finally
            {
                request.Dispose();
                if (this != null && m_Request == request) { m_Request = null; m_Busy = false; Repaint(); }
            }
        }
    }
}
