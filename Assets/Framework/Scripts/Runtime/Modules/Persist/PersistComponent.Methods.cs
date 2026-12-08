/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PersistComponent.Methods.cs
 * author:    taoye
 * created:   2026/12/8
 * descrip:   Persist 组件私有方法
 ***************************************************************/

using System;
using System.Text.RegularExpressions;
using Cysharp.Threading.Tasks;

namespace NovaFramework.Runtime
{
    public sealed partial class PersistComponent : FrameworkComponent
    {
        /// <summary>校验组件加载状态与业务存档标识，避免把业务分类解释为任意文件路径。</summary>
        /// <param name="classify">要读取或提交的分类文件名。</param>
        /// <param name="item">分类内的字符串条目名。</param>
        /// <exception cref="InvalidOperationException">加载未成功。</exception>
        /// <exception cref="ArgumentException">分类或条目无效。</exception>
        private void RequireFileFragmentEntry(string classify, string item)
        {
            if (m_LoadTask == null || m_LoadTask.Task.Status != UniTaskStatus.Succeeded)
                throw new InvalidOperationException("请先成功完成 Nova.Persist.LoadAsync() 再访问存档。");

            // 分类直接组成 .dat 文件名。各平台的 GetInvalidFileNameChars 不同，这里固定采用同一组限制。
            if (string.IsNullOrWhiteSpace(classify) || Regex.IsMatch(classify, @"[<>:""/\\|?*\x00-\x1f]|[ .]\z") ||
                Regex.IsMatch(classify, @"\A(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(COM|LPT)[1-9¹²³]) *(\.|\z)",
                    RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
                throw new ArgumentException("classify 必须是有效的单个跨平台文件名。", nameof(classify));

            if (string.IsNullOrEmpty(item))
                throw new ArgumentException("item 不得为 null 或空字符串。", nameof(item));
        }

        /// <summary>
        /// 内部并行调度三个存储实现的 Initialize；任一失败时 Log.Error 并向上抛出。
        /// </summary>
        /// <returns>初始化完成的 UniTask。</returns>
        private async UniTask RunLoadAsync()
        {
            try
            {
                if (m_UseAESForPlayerPrefs || m_UseAESForFileFragment || m_UseAESForSQLite)
                {
                    // 默认 AES 凭据由 Config 生命周期注入；必须在任一存储实现初始化前阻断，避免懒解密返回空数据或覆盖旧存档。
                    Util.Encrypt.AES.EnsureDefaultKeyAndIVReady();
                }

                await UniTask.WhenAll(
                    ((PersistManagerBase<PlayerPrefsManagerConfig>)m_PlayerPrefsManager).Initialize(new PlayerPrefsManagerConfig
                    {
                        UseAESEncrypt = m_UseAESForPlayerPrefs,
                        AutoSaveInterval = m_AutoSaveIntervalPlayerPrefs,
                    }),
                    ((PersistManagerBase<FileFragmentManagerConfig>)m_FileFragmentManager).Initialize(new FileFragmentManagerConfig
                    {
                        UseAESEncrypt = m_UseAESForFileFragment,
                        AutoSaveInterval = m_AutoSaveIntervalFileFragment,
                    }),
                    ((PersistManagerBase<SQLiteManagerConfig>)m_SQLiteManager).Initialize(new SQLiteManagerConfig
                    {
                        UseAESEncrypt = m_UseAESForSQLite,
                        CipherPassword = m_SQLiteCipherPassword,
                        AutoSaveInterval = m_AutoSaveIntervalSQLite,
                    })
                );
            }
            catch (System.Exception ex)
            {
                Log.Error(LogTag.Persist, "PersistComponent.LoadAsync 初始化失败: {0}", ex.Message);
                throw;
            }
        }
    }
}
