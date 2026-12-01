import { AppShell } from '../components/AppShell'
import { PublicHeader } from '../components/PublicHeader'
import { useAuth } from '../hooks/useAuth'

function PrivacyContent() {
  return (
    <main className="page-enter mx-auto max-w-3xl px-4 py-10 leading-8 text-text-muted" dir="rtl">
      <h1 className="mb-4 text-2xl font-bold text-text">حریم خصوصی و اطلاعیه حقوقی (نسخه توسعه)</h1>
      <p>این صفحه یک اطلاعیه مرحله توسعه است و پیش از عرضه تجاری نیازمند بازبینی حقوقی رسمی است.</p>
      <ul className="mt-4 list-disc space-y-2 pr-5">
        <li>سؤال‌های شما در تاریخچه گفتگو ذخیره می‌شوند.</li>
        <li>در صورت فعال بودن استنتاج زنده، سؤال و شواهد حقوقی انتخاب‌شده به OpenRouter و ارائه‌دهنده مدل ارسال می‌شود.</li>
        <li>ذخیره بردارهای حقوقی به‌صورت محلی در استقرار برنامه انجام می‌شود؛ اما استنتاج مدل کاملاً محلی نیست.</li>
        <li>از ارسال اطلاعات شخصی یا محرمانه غیرضروری خودداری کنید.</li>
        <li>منابع حقوقی پایگاه دانش به‌صورت مستقل تأیید نشده‌اند و پاسخ‌ها ممکن است ناقص یا نادرست باشند.</li>
        <li>تکس یار جایگزین مشاوره متخصص حقوقی یا مالی نیست.</li>
      </ul>
    </main>
  )
}

export function PrivacyPage() {
  const { user } = useAuth()
  if (user) {
    return (
      <AppShell title="حریم خصوصی">
        <PrivacyContent />
      </AppShell>
    )
  }
  return (
    <div className="min-h-screen">
      <PublicHeader />
      <PrivacyContent />
    </div>
  )
}
