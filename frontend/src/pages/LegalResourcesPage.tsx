import { useRef, useState, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BookOpen, BriefcaseBusiness, Building2, FileText, FolderUp, HeartHandshake, Landmark, Scale, ShieldCheck, X } from 'lucide-react'
import { AppShell } from '../components/AppShell'

const libraries = [
  { title: 'قوانین و مقررات جمهوری اسلامی ایران', description: 'دسترسی سازمان‌یافته به مجموعه قوانین و مقررات برای توسعه دانش حقوقی شما.', icon: Landmark, color: '#84c9b0' },
  { title: 'آرای وحدت رویه و آرای قضایی', description: 'مرور رویه‌های قضایی و آرای منتخب در کنار متون قانونی مرتبط.', icon: Scale, color: '#d5aa51' },
  { title: 'قوانین مالیاتی', description: 'مجموعه‌ای تخصصی برای بررسی تکالیف، معافیت‌ها و موضوعات مالیاتی.', icon: Building2, color: '#94b9ef' },
  { title: 'حقوق تجارت و شرکت‌ها', description: 'منابع مرتبط با فعالیت تجاری، ساختار شرکت‌ها و مسئولیت مدیران.', icon: BriefcaseBusiness, color: '#baabed' },
  { title: 'قانون کار و تأمین اجتماعی', description: 'منابع روابط کار، تعهدات کارفرما و حمایت‌های بیمه‌ای و اجتماعی.', icon: ShieldCheck, color: '#83cbd0' },
  { title: 'حقوق مدنی و خانواده', description: 'مجموعه‌ای برای بررسی قراردادها، حقوق اشخاص و مسائل خانواده.', icon: HeartHandshake, color: '#e5b3a5' },
]

export function LegalResourcesPage() {
  const dialog = useRef<HTMLDialogElement>(null)
  const [selected, setSelected] = useState('')
  const explain = (title: string) => {
    setSelected(title)
    dialog.current?.showModal()
  }

  return (
    <AppShell title="منابع حقوقی من">
      <main className="resources-page" dir="rtl">
        <header className="resources-heading">
          <div>
            <p className="resources-eyebrow"><BookOpen size={16} aria-hidden /> دانش حقوقی، متناسب با نیاز شما</p>
            <h1>منابع حقوقی من</h1>
            <p className="text-text-muted leading-8">مسیر آینده تکس‌یار برای گسترش دانش حقوقی شخصی و سازمانی شما.</p>
          </div>
          <Link to="/chat" className="btn btn-outline px-4 py-2"><ArrowRight size={16} aria-hidden /> بازگشت به گفتگو</Link>
        </header>

        <section className="resource-upload" aria-labelledby="personal-documents-title">
          <div className="resource-upload-copy">
            <span className="resource-badge">به‌زودی</span>
            <h2 id="personal-documents-title">اسناد اختصاصی من</h2>
            <p>اسناد و مدارک حقوقی اختصاصی خود را در آینده به تکس‌یار اضافه کنید و از دانش سازمانی خود در پاسخ‌گویی حقوقی بهره ببرید.</p>
            <p className="resource-upload-note"><ShieldCheck size={18} aria-hidden /> این بخش نمایشی است؛ در حال حاضر هیچ فایلی دریافت یا ذخیره نمی‌شود.</p>
          </div>
          <button type="button" className="resource-card resource-upload-area" onClick={() => explain('اسناد اختصاصی من')} aria-label="اسناد اختصاصی من — آشنایی با قابلیت آینده">
            <span className="resource-icon resource-upload-icon"><FolderUp size={30} aria-hidden /></span>
            <strong>فضایی برای اسناد حقوقی شما</strong>
            <span className="text-sm text-text-muted">امکان افزودن فایل به‌زودی فراهم می‌شود</span>
            <span className="resource-formats" dir="ltr">{['PDF', 'DOCX', 'TXT', 'XLSX'].map(format => <span key={format}>{format}</span>)}</span>
            <span className="text-xs text-accent-light">آشنایی با قابلیت آینده</span>
          </button>
        </section>

        <section aria-labelledby="legal-library-title">
          <div className="resource-library-heading">
            <div><h2 id="legal-library-title">کتابخانه پایگاه‌های حقوقی</h2><p className="text-text-muted leading-8">منابع حقوقی موردنیاز خود را برای توسعه دانش دستیار هوشمند انتخاب کنید.</p></div>
            <span className="resource-library-note">انتخاب منابع به‌زودی</span>
          </div>
          <p className="resource-availability">کارت‌های زیر معرفی قابلیت‌های آینده‌اند و هنوز امکان انتخاب یا اتصال آن‌ها فعال نیست. پاسخ‌های فعلی بر اساس منابع موجود سامانه تهیه می‌شوند.</p>
          <div className="resource-library-grid">
            {libraries.map(({ title, description, icon: Icon, color }) => (
              <button type="button" className="resource-card resource-library-card" key={title} style={{ '--resource-color': color } as CSSProperties} onClick={() => explain(title)}>
                <span className="resource-card-top"><span className="resource-icon"><Icon size={25} aria-hidden /></span><span className="resource-badge">به‌زودی</span></span>
                <h3>{title}</h3><p>{description}</p>
                <span className="resource-card-footer">درباره این منبع <BookOpen size={15} aria-hidden /></span>
              </button>
            ))}
          </div>
        </section>

        <dialog ref={dialog} className="resource-dialog" aria-labelledby="resource-dialog-title" aria-describedby="resource-dialog-description">
          <div className="flex items-center justify-between gap-4"><span className="resource-badge">به‌زودی</span><button type="button" className="btn btn-ghost p-2" aria-label="بستن توضیحات" onClick={() => dialog.current?.close()}><X size={20} aria-hidden /></button></div>
          <FileText size={32} className="my-5 text-accent-light" aria-hidden />
          <h2 id="resource-dialog-title">{selected}</h2>
          <p id="resource-dialog-description">این قابلیت در حال حاضر در دسترس نیست. پس از آماده‌شدن، جزئیات دسترسی و استفاده اعلام می‌شود. در این نسخه، هیچ فایل یا انتخابی ثبت نمی‌شود.</p>
          <button type="button" className="btn btn-primary mt-6 w-full py-3" onClick={() => dialog.current?.close()}>متوجه شدم</button>
        </dialog>
      </main>
    </AppShell>
  )
}
