/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PersistComponent.cs
 * author:    taoye
 * created:   2026/3/18
 * descrip:   Persist 组件
 ***************************************************************/

using System;
using Cysharp.Threading.Tasks;
using UnityEngine;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// Persist 组件。显式初始化三个存储实现，并提供按分类保存和读取 FileFragment 字符串的业务入口。
    /// </summary>
    [DisallowMultipleComponent]
    public sealed partial class PersistComponent : FrameworkComponent
    {
        /// <summary>
        /// 唤醒：通过 TypeCreator 反射创建三个持久化 Manager 实例。
        /// </summary>
        protected override void Awake()
        {
            base.Awake();

            m_PlayerPrefsManager = Util.TypeCreator.Create<IPlayerPrefsManager>(m_CurPlayerPrefsManagerTypeName);
            if (m_PlayerPrefsManager == null)
            {
                throw new InvalidOperationException("IPlayerPrefsManager 创建失败，请检查 Inspector 中的 CurPlayerPrefsManagerTypeName。");
            }

            m_FileFragmentManager = Util.TypeCreator.Create<IFileFragmentManager>(m_CurFileFragmentManagerTypeName);
            if (m_FileFragmentManager == null)
            {
                throw new InvalidOperationException("IFileFragmentManager 创建失败，请检查 Inspector 中的 CurFileFragmentManagerTypeName。");
            }

            m_SQLiteManager = Util.TypeCreator.Create<ISQLiteManager>(m_CurSQLiteManagerTypeName);
            if (m_SQLiteManager == null)
            {
                throw new InvalidOperationException("ISQLiteManager 创建失败，请检查 Inspector 中的 CurSQLiteManagerTypeName。");
            }
        }

        /// <summary>
        /// 异步初始化所有 Manager。由 ProcedurePreload 显式 await，保证后续业务读写命中已就绪状态。
        /// 幂等：首次调用启动三个存储实现的 Initialize WhenAll；共享任务支持并发与完成后重复等待。
        /// </summary>
        /// <returns>三个存储实现初始化完成的 UniTask。</returns>
        public UniTask LoadAsync()
        {
#if UNITY_EDITOR
            // Editor 隐私存档维护未结束时先拒绝读取，包含禁用 Domain Reload 的已有加载任务。
            PrivacyAesMaintenanceGuard.AssertReady();
#endif
            if (m_LoadTask != null)
            {
                return m_LoadTask.Task;
            }

            // AsyncLazy 统一保存结果并分发多个等待者；不直接复用已消费的异步状态机任务。
            m_LoadTask = RunLoadAsync().ToAsyncLazy();
            return m_LoadTask.Task;
        }

        /// <summary>读取已加载的 FileFragment 分类中的字符串，条目缺失时返回指定默认值。</summary>
        /// <param name="classify">单个跨平台文件名，不含路径、保留设备名或末尾空格与点。</param>
        /// <param name="item">分类内的非空条目名。</param>
        /// <param name="defaultValue">条目缺失时返回的值。</param>
        /// <returns>当前缓存的值或默认值。读取缓存不能证明上次保存成功。</returns>
        /// <exception cref="InvalidOperationException">组件尚未成功完成 LoadAsync。</exception>
        /// <exception cref="ArgumentException">分类或条目名无效。</exception>
        public string ReadFileFragmentString(string classify, string item, string defaultValue = "")
        {
            RequireFileFragmentEntry(classify, item);
            return m_FileFragmentManager.GetString(classify, item, defaultValue);
        }

        /// <summary>更新字符串并立即保存其所属的整个 FileFragment 分类；写入失败时原样传播存储异常。</summary>
        /// <param name="classify">单个跨平台文件名，不含路径、保留设备名或末尾空格与点。</param>
        /// <param name="item">分类内的非空条目名。</param>
        /// <param name="value">要保存的字符串，默认存储实现将 null 作为空串保存。</param>
        /// <returns>分类保存结果。未成功时缓存可能已更新，应重试同一业务快照。</returns>
        /// <exception cref="InvalidOperationException">组件尚未成功完成 LoadAsync。</exception>
        /// <exception cref="ArgumentException">分类或条目名无效。</exception>
        public bool SaveFileFragmentString(string classify, string item, string value)
        {
            RequireFileFragmentEntry(classify, item);
            m_FileFragmentManager.SetString(classify, item, value);
            return m_FileFragmentManager.Save(classify);
        }

        /// <summary>
        /// 销毁时清理管理器引用与缓存任务。Shutdown 由 FrameworkManagersGroup 统一调度。
        /// </summary>
        private void OnDestroy()
        {
            m_PlayerPrefsManager = null;
            m_FileFragmentManager = null;
            m_SQLiteManager = null;
            m_LoadTask = null;
        }
    }
}
