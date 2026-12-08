/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NetworkCmdMigration.Apply.cs
 * author:    taoye
 * created:   2026/12/04
 * descrip:   保存旧表迁移前的精确备份，发布双工作簿、独立导出物和当前组件配置
 ***************************************************************/

using System;
using System.IO;
using System.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.SceneManagement;
using IOPath = System.IO.Path;

namespace NovaFramework.Editor
{
    internal static partial class NetworkCmdMigration
    {
        /// <summary>仅在使用者确认所见计划后执行；返回可用于人工恢复的备份目录。</summary>
        internal static string Apply(NetworkComponent component, Plan plan) => Apply(component, plan, null);

        /// <summary>确认前重新核对源、配置和正式目标。可在工作簿替换后注入故障以测试原始资产恢复。</summary>
        internal static string Apply(NetworkComponent component, Plan plan, Action afterWorkbookReplacement)
        {
            if (component == null || plan?.Component != component || plan.Conflicts.Count != 0)
                throw new InvalidOperationException("请先取得此组件没有冲突的迁移预览。");
            if (EditorApplication.isPlayingOrWillChangePlaymode || EditorApplication.isCompiling || BuildPipeline.isBuildingPlayer)
                throw new InvalidOperationException("请等待编辑器回到可编辑状态，再确认迁移。");
            using var lease = EditorUtil.FileSystem.AcquireWorkspace(plan.Legacy);
            var fresh = Preview(component);
            if (fresh.Conflicts.Count > 0) throw new InvalidOperationException(string.Join("\n", fresh.Conflicts));
            if (plan.Identity != fresh.Identity || !plan.Digests.SequenceEqual(fresh.Digests) ||
                !plan.Targets.SetEquals(fresh.Targets))
                throw new InvalidOperationException("预览后工作簿、包、组件配置或目标文件已变化，请重新预览。");

            string id = DateTime.UtcNow.ToString("yyyyMMdd-HHmmss") + "-" + Guid.NewGuid().ToString("N");
            var backup = new NetworkCmdMigrationBackup(IOPath.GetFullPath(IOPath.Combine("Library/Nova/NetworkCmdMigrations", id)));
            var settings = component.NetworkSettings.NetCmdSettings;
            var builtinUnit = fresh.Projected.NetCmdUnits.Single(u => NetworkBuiltinLocation.IsReserved(u.SourcePath));
            bool registrationChanged = false, assetsChanged = false;
            string stage = IOPath.Combine(backup.Root, "staging");
            string config = Asset(EditorUtil.Luban.ConfigSyncer.GetConfigDirPath(settings.SourceDirPath));
            EditorApplication.LockReloadAssemblies();
            AssetDatabase.DisallowAutoRefresh();
            try
            {
                Directory.CreateDirectory(stage);
                string stagedProject = IOPath.Combine(stage, LegacyFile);
                string stagedBuiltin = IOPath.Combine(stage, NetworkBuiltinLocation.FileName);
                NetworkBuiltinWorkbook.WriteLegacyMigration(fresh.Analysis, fresh.Legacy, stagedProject, stagedBuiltin,
                    NetworkBuiltinWorkbook.TemplatePath, NetworkBuiltinWorkbook.GetMigrationSourceFiles());
                void CaptureAsset(string path)
                {
                    backup.Capture(path);
                    backup.Capture(path + ".meta");
                }
                CaptureAsset(fresh.Legacy);
                CaptureAsset(fresh.Builtin);
                // 持久备份复制过程可能耗时；拒绝覆盖此期间修改的源或输出。
                foreach (var file in fresh.Digests)
                {
                    string current = File.Exists(file.Key) ? GenerateActionCommon.ComputeFileHash(file.Key, default) : null;
                    if (current != file.Value) throw new IOException("备份期间文件已变化，请重新预览：" + file.Key);
                }
                NetworkBuiltinWorkbook.ThrowIfOpen(fresh.Legacy);
                NetworkBuiltinWorkbook.ThrowIfOpen(fresh.Builtin);
                backup.SetStatus("applying");
                // 两份工作簿也经现有事务发布，旧表的 meta 和 GUID 继续沿用。
                using (var workbooks = new EditorUtil.FileSystem.OutputApplier(stage))
                {
                    workbooks.AddReplacement(stagedProject, fresh.Legacy);
                    workbooks.AddReplacement(stagedBuiltin, fresh.Builtin);
                    assetsChanged = true;
                    workbooks.Apply();
                }
                afterWorkbookReplacement?.Invoke();
                // 正式导出器会更新模块配置；其余资产等实际即将写入时才备份，避免失败时覆盖并行编辑。
                var configSnapshot = new Plan();
                FreezeConfig(configSnapshot, config);
                string configRoot = IOPath.GetFullPath(config);
                var plannedConfig = fresh.Digests.Where(f => f.Key == configRoot + ".meta" ||
                    f.Key.StartsWith(configRoot + IOPath.DirectorySeparatorChar, StringComparison.Ordinal));
                if (!configSnapshot.Digests.SequenceEqual(plannedConfig))
                    throw new IOException("导出配置已变化，请重新预览：" + config);
                backup.CaptureTree(config);
                var operations = new NetworkExporter.ExportOperations { RefreshAssetDatabase = null };
                operations.BeforeCmdPublish = paths =>
                {
                    var outputs = paths.Select(Asset).Select(p => p.EndsWith(".meta", StringComparison.Ordinal)
                        ? p.Substring(0, p.Length - 5) : p).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
                    foreach (var item in outputs)
                    {
                        if (item.StartsWith(config + "/", StringComparison.Ordinal)) continue;
                        if (!fresh.Targets.Contains(item))
                            throw new InvalidDataException("正式导出包含未预览的文件：" + item);
                        CheckUnchanged(fresh, item);
                    }
                    foreach (var item in outputs) CaptureAsset(item);
                };
                if (!NetworkExporter.ExportNetCmds(fresh.Projected, NetworkExporter.ExportMode.All,
                        component.NetworkSettings.DataFormat, null, operations))
                    throw new InvalidOperationException("指令表导出失败，具体原因见 Unity Console。");
                foreach (var unit in fresh.Projected.NetCmdUnits)
                    if (!File.Exists(unit.DatasExportPath)) throw new IOException("导出缺少数据文件：" + unit.DatasExportPath);
                if (!File.Exists(IOPath.Combine(fresh.Code, "TbNetworkCmdsBuiltin.cs")))
                    throw new IOException("导出缺少 TbNetworkCmdsBuiltin.cs。");

                if (OwnerPath(component) != fresh.Container) throw new IOException("组件位置已变化，请重新预览。");
                CheckUnchanged(fresh, fresh.Container);
                CaptureAsset(fresh.Container);
                settings.NetCmdUnits.Add(builtinUnit);
                registrationChanged = true;
                SaveRegistration(component, fresh.Container);
                backup.SetStatus("completed");
            }
            catch (Exception cause)
            {
                Exception failure = cause;
                try
                {
                    if (registrationChanged)
                    {
                        settings.NetCmdUnits.Remove(builtinUnit);
                        if (PrefabUtility.IsPartOfPrefabInstance(component))
                            PrefabUtility.RecordPrefabInstancePropertyModifications(component);
                    }
                    if (assetsChanged) backup.Restore();
                    backup.SetStatus(assetsChanged ? "rolled-back" : "cancelled");
                }
                catch (Exception recovery)
                {
                    failure = new AggregateException("自动恢复未完成，请保留备份并按迁移说明恢复。", cause, recovery);
                }
                var error = new InvalidOperationException($"{failure.Message}\n备份目录：{backup.Root}", failure);
                error.Data["BackupDirectory"] = backup.Root;
                throw error;
            }
            finally
            {
                try
                {
                    if (Directory.Exists(stage)) Directory.Delete(stage, true);
                }
                finally
                {
                    try { AssetDatabase.AllowAutoRefresh(); if (assetsChanged) AssetDatabase.Refresh(); }
                    finally { EditorApplication.UnlockReloadAssemblies(); }
                }
            }
            return backup.Root;
        }

        /// <summary>即将发布或保存资产时一同复核其内容和 Unity 标识。</summary>
        private static void CheckUnchanged(Plan plan, string asset)
        {
            foreach (var path in new[] { asset, asset + ".meta" })
            {
                var digest = File.Exists(path) ? GenerateActionCommon.ComputeFileHash(path, default) : null;
                if (plan.Digests[IOPath.GetFullPath(path)] != digest)
                    throw new IOException("迁移期间目标文件已被修改：" + path);
            }
        }

        /// <summary>仅保存预览中已确认且此前干净的场景或项目自有 Prefab。</summary>
        private static void SaveRegistration(NetworkComponent component, string path)
        {
            if (PrefabUtility.IsPartOfPrefabInstance(component))
                PrefabUtility.RecordPrefabInstancePropertyModifications(component);
            EditorUtility.SetDirty(component);
            var stage = PrefabStageUtility.GetPrefabStage(component.gameObject);
            if (stage != null)
            {
                PrefabUtility.SaveAsPrefabAsset(stage.prefabContentsRoot, path, out bool ok);
                if (!ok) throw new IOException("无法保存当前 Prefab：" + path);
            }
            else if (EditorUtility.IsPersistent(component))
            {
                PrefabUtility.SavePrefabAsset(component.transform.root.gameObject, out bool ok);
                if (!ok) throw new IOException("无法保存 Network Prefab：" + path);
            }
            else
            {
                var scene = component.gameObject.scene;
                EditorSceneManager.MarkSceneDirty(scene);
                if (!EditorSceneManager.SaveScene(scene)) throw new IOException("无法保存 Network 所在场景：" + path);
            }
        }
    }
}
