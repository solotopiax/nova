/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  PrefabInstanceTag.cs
 * author:    taoye
 * created:   2026/5/15
 * descrip:   PrefabManager 实例化时自动挂载的钩子组件，OnDestroy 单路径回收 handle
 ***************************************************************/

using System;
using UnityEngine;

namespace NovaFramework.Runtime
{
    /// <summary>
    /// PrefabManager 实例化时挂在每个 GameObject 上的钩子组件。
    /// 唯一职责：通过 Release 通知 PrefabManager 释放对应 IAssetHandle。
    /// </summary>
    /// <remarks>
    /// 两条入口共用 Release：PrefabManager.Destroy 主动调用，确保从未启用、Unity 不派发 OnDestroy 的对象也释放；
    /// 业务原生 Object.Destroy / 父节点销毁链 / 场景切换则由 OnDestroy 调用。Release 幂等。
    /// </remarks>
    [DisallowMultipleComponent]
    public sealed class PrefabInstanceTag : MonoBehaviour
    {
        /// <summary>
        /// 本实例对应的强类型资源句柄，由 PrefabManager.RecordInstance 注入。
        /// </summary>
        internal IAssetHandle<GameObject> Handle;
        /// <summary>
        /// OnDestroy 触发时的回调，由 PrefabManager.RecordInstance 注入。
        /// 参数为本组件实例，PrefabManager 用于反查字典并释放 Handle。
        /// </summary>
        internal Action<PrefabInstanceTag> OnDestroyed;

        /// <summary>
        /// 主动释放本实例的句柄；可由 PrefabManager.Destroy 在 Object.Destroy 前调用。
        /// 与 Unity Message OnDestroy 共用同一幂等释放路径，保证从未启用的对象也能及时回收。
        /// </summary>
        internal void Release()
        {
            Action<PrefabInstanceTag> cb = OnDestroyed;
            OnDestroyed = null;
            Handle = null;
            cb?.Invoke(this);
        }

        /// <summary>
        /// Unity Message：GameObject 被销毁时触发，通知 PrefabManager 释放 Handle。
        /// </summary>
        private void OnDestroy()
        {
            Release();
        }
    }
}
