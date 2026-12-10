/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  MailTrackEvents.cs
 * author:    shanmao
 * created:   2026/12/9
 * descrip:   GameMail 埋点事件名与字段名常量
 ***************************************************************/

namespace NovaFramework.Kit.Network.GameMail.Runtime
{
    /// <summary>
    /// GameMail 埋点事件名，与包内 Nova/Tracks/Tracks.xlsx 的“打点表-GameMail”一致。
    /// </summary>
    internal static class MailTrackEvents
    {
        public const string Claim = "nova_gamemail_claim";
        public const string ClaimAll = "nova_gamemail_claim_all";
        public const string DeleteRead = "nova_gamemail_delete_read";
        public const string DeleteAllRead = "nova_gamemail_delete_all_read";
    }

    /// <summary>
    /// GameMail 埋点字段名，与包内 Nova/Tracks/Tracks.xlsx 的“打点表-GameMail”一致。
    /// </summary>
    internal static class MailTrackFields
    {
        public const string ClaimMailId = "nova_gamemail_claim_mail_id";
        public const string ClaimResult = "nova_gamemail_claim_result";
        public const string ClaimErrorCode = "nova_gamemail_claim_error_code";
        public const string ClaimRewardKinds = "nova_gamemail_claim_reward_kinds";
        public const string ClaimDurationMs = "nova_gamemail_claim_duration_ms";
        public const string ClaimAllResult = "nova_gamemail_claim_all_result";
        public const string ClaimAllErrorCode = "nova_gamemail_claim_all_error_code";
        public const string ClaimAllRewardKinds = "nova_gamemail_claim_all_reward_kinds";
        public const string ClaimAllUnclaimableCount = "nova_gamemail_claim_all_unclaimable_count";
        public const string ClaimAllDurationMs = "nova_gamemail_claim_all_duration_ms";
        public const string DeleteReadMailId = "nova_gamemail_delete_read_mail_id";
        public const string DeleteReadResult = "nova_gamemail_delete_read_result";
        public const string DeleteReadErrorCode = "nova_gamemail_delete_read_error_code";
        public const string DeleteReadDurationMs = "nova_gamemail_delete_read_duration_ms";
        public const string DeleteAllReadResult = "nova_gamemail_delete_all_read_result";
        public const string DeleteAllReadErrorCode = "nova_gamemail_delete_all_read_error_code";
        public const string DeleteAllReadDeletedCount = "nova_gamemail_delete_all_read_deleted_count";
        public const string DeleteAllReadDurationMs = "nova_gamemail_delete_all_read_duration_ms";
    }
}
