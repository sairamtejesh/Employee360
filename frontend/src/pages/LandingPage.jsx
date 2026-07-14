import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  Bot,
  BrainCircuit,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleDollarSign,
  ClipboardCheck,
  Command,
  Fingerprint,
  Gauge,
  LineChart as LineChartIcon,
  MessageSquareText,
  Network,
  Orbit,
  ShieldCheck,
  Sparkles,
  Star,
  UsersRound,
  WandSparkles,
  Zap,
} from "lucide-react";
import { Badge } from "../components/ui/badge.jsx";
import { Button } from "../components/ui/button.jsx";
import { Card, CardContent } from "../components/ui/card.jsx";
import { cn } from "../utils/cn.js";

const companies = ["Northstar", "Apex Cloud", "BluePeak", "VertexOps", "NovaWorks", "ScaleDesk"];

const bentoFeatures = [
  {
    title: "Unified Workforce Graph",
    body: "Employees, roles, teams, projects, work updates, leave, and approvals connected as one operational model.",
    icon: Network,
    className: "lg:col-span-2",
  },
  {
    title: "Executive Command Center",
    body: "Live performance, attendance, task load, and team health without spreadsheet drift.",
    icon: Gauge,
  },
  {
    title: "Secure Multi-Tenant Control",
    body: "Organization isolation, role-based screens, and admin permissions for enterprise operations.",
    icon: ShieldCheck,
  },
  {
    title: "Task and Work Intelligence",
    body: "Daily updates become searchable context for managers, HR leaders, and founders.",
    icon: ClipboardCheck,
    className: "lg:col-span-2",
  },
  {
    title: "Automated Notification Layer",
    body: "Email, push, realtime alerts, and approval loops designed for distributed teams.",
    icon: Zap,
  },
];

const analyticsData = [
  { day: "Mon", output: 72, focus: 58, risk: 12 },
  { day: "Tue", output: 81, focus: 64, risk: 10 },
  { day: "Wed", output: 78, focus: 69, risk: 8 },
  { day: "Thu", output: 92, focus: 74, risk: 6 },
  { day: "Fri", output: 88, focus: 79, risk: 9 },
  { day: "Sat", output: 64, focus: 52, risk: 14 },
  { day: "Sun", output: 58, focus: 49, risk: 11 },
];

const utilizationData = [
  { name: "Engineering", value: 86, fill: "#22d3ee" },
  { name: "Operations", value: 74, fill: "#a78bfa" },
  { name: "Sales", value: 68, fill: "#34d399" },
  { name: "HR", value: 92, fill: "#f8fafc" },
];

const pricing = [
  {
    name: "Growth",
    price: "$8",
    sub: "per employee/month",
    description: "For teams replacing spreadsheets with a real operating system.",
    features: ["Employee hub", "Tasks and updates", "Leave workflows", "Core analytics"],
  },
  {
    name: "Enterprise",
    price: "Custom",
    sub: "annual platform agreement",
    description: "For companies that need governance, scale, and hands-on rollout.",
    features: ["Unlimited branches", "Advanced permissions", "Priority support", "Custom reporting"],
    featured: true,
  },
  {
    name: "Global",
    price: "Custom",
    sub: "multi-region deployment",
    description: "For complex organizations with compliance and integration needs.",
    features: ["Dedicated success", "SAML-ready roadmap", "Audit controls", "Integration advisory"],
  },
];

const testimonials = [
  {
    quote: "MyHub made our daily operating rhythm visible. It feels like a control room for people, projects, and execution.",
    name: "Maya Raman",
    role: "COO, VertexOps",
  },
  {
    quote: "The product has the polish our executives expect and the practical workflows our branch managers actually use every day.",
    name: "Arjun Mehta",
    role: "Founder, ScaleDesk",
  },
  {
    quote: "We finally moved from scattered HR data to one high-confidence view of attendance, leave, tasks, and performance.",
    name: "Elena Brooks",
    role: "People Lead, NovaWorks",
  },
];

const dashboardCards = [
  ["Workforce Health", "94%", "+12%", UsersRound],
  ["Task Velocity", "2.8k", "+31%", LineChartIcon],
  ["Approval SLA", "18m", "-42%", Command],
];

const section = {
  hidden: { opacity: 0, y: 32 },
  show: { opacity: 1, y: 0, transition: { duration: 0.7, ease: [0.22, 1, 0.36, 1] } },
};

export default function LandingPage() {
  const [testimonial, setTestimonial] = useState(0);
  const [chartMode, setChartMode] = useState("output");
  const reduceMotion = useReducedMotion();
  const activeTestimonial = testimonials[testimonial];

  const kpis = useMemo(
    () => [
      ["38%", "faster manager reviews"],
      ["99.9%", "uptime architecture target"],
      ["8", "enterprise modules unified"],
      ["24/7", "real-time operating context"],
    ],
    []
  );

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#030712] text-white">
      <AuroraBackground />
      <Navbar />

      <section className="relative mx-auto grid min-h-[calc(100vh-5rem)] w-full max-w-7xl grid-cols-1 items-center gap-10 px-4 pb-16 pt-28 sm:px-6 lg:grid-cols-[0.94fr_1.06fr] lg:px-8 lg:pt-24">
        <motion.div initial="hidden" animate="show" variants={section} className="relative z-10">
          <Badge>
            <Sparkles className="h-3.5 w-3.5" />
            AI-native workforce operating system
          </Badge>
          <h1 className="mt-6 max-w-4xl text-5xl font-semibold leading-none tracking-normal text-white sm:text-6xl lg:text-7xl">
            MyHub for companies that operate at enterprise speed.
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-300 sm:text-xl">
            A liquid-glass command center for workforce intelligence, task execution, leave operations, and real-time analytics.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Button asChild size="lg">
              <Link to="/admin/login">
                Start enterprise demo <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
            <Button asChild variant="secondary" size="lg">
              <Link to="/employee/login">View employee portal</Link>
            </Button>
          </div>
          <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {kpis.map(([value, label]) => (
              <Card key={label} className="bg-white/[0.045]">
                <CardContent className="p-4">
                  <div className="text-2xl font-semibold text-white">{value}</div>
                  <div className="mt-1 text-xs leading-5 text-slate-400">{label}</div>
                </CardContent>
              </Card>
            ))}
          </div>
        </motion.div>

        <motion.div
          initial={reduceMotion ? false : { opacity: 0, rotateX: 12, rotateY: -16, y: 30 }}
          animate={reduceMotion ? false : { opacity: 1, rotateX: 0, rotateY: 0, y: 0 }}
          transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
          className="relative z-10 [perspective:1400px]"
        >
          <DashboardShowcase reduceMotion={reduceMotion} />
        </motion.div>
      </section>

      <TrustedCompanies />
      <BentoFeatures />
      <DashboardDeepDive />
      <AnalyticsSection chartMode={chartMode} setChartMode={setChartMode} />
      <AiAssistant />
      <Testimonials active={activeTestimonial} index={testimonial} setIndex={setTestimonial} />
      <Pricing />
      <FinalCta />
      <Footer />
    </main>
  );
}

function Navbar() {
  return (
    <header className="fixed inset-x-0 top-0 z-50 border-b border-white/10 bg-slate-950/45 backdrop-blur-2xl">
      <div className="mx-auto flex h-20 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link to="/" className="flex items-center gap-3">
          <img className="h-10 w-10 rounded-md object-contain" src="/myhub-logo.png" alt="" />
          <span className="text-base font-semibold tracking-normal text-white">MyHub</span>
        </Link>
        <nav className="hidden items-center gap-7 text-sm font-medium text-slate-300 lg:flex">
          <a href="#features">Features</a>
          <a href="#showcase">Dashboard</a>
          <a href="#analytics">Analytics</a>
          <a href="#pricing">Pricing</a>
        </nav>
        <div className="flex items-center gap-2">
          <Button asChild variant="ghost" className="hidden sm:inline-flex">
            <Link to="/admin/login">Sign in</Link>
          </Button>
          <Button asChild>
            <Link to="/app">Open app</Link>
          </Button>
        </div>
      </div>
    </header>
  );
}

function AuroraBackground() {
  return (
    <div className="pointer-events-none fixed inset-0 overflow-hidden">
      <div className="aurora-field" />
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_0%,rgba(255,255,255,0.12),transparent_32rem)]" />
      <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.035)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.035)_1px,transparent_1px)] bg-[size:72px_72px] [mask-image:linear-gradient(to_bottom,black,transparent_82%)]" />
    </div>
  );
}

function TrustedCompanies() {
  return (
    <motion.section
      variants={section}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, margin: "-120px" }}
      className="relative z-10 mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8"
    >
      <div className="rounded-lg border border-white/10 bg-white/[0.045] p-5 backdrop-blur-2xl">
        <p className="text-center text-sm font-medium text-slate-400">Trusted by modern operating teams scaling across regions</p>
        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {companies.map((company) => (
            <div key={company} className="rounded-md border border-white/8 bg-white/[0.045] px-4 py-3 text-center text-sm font-semibold text-slate-300">
              {company}
            </div>
          ))}
        </div>
      </div>
    </motion.section>
  );
}

function BentoFeatures() {
  return (
    <Section id="features" eyebrow="Bento features" title="Every enterprise workflow, composed into one luminous system.">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {bentoFeatures.map((feature) => (
          <motion.article
            key={feature.title}
            whileHover={{ y: -6, rotateX: 2, rotateY: -2 }}
            className={cn("group min-h-64 rounded-lg border border-white/10 bg-white/[0.055] p-6 shadow-[0_24px_80px_rgba(0,0,0,0.28)] backdrop-blur-2xl", feature.className)}
          >
            <div className="flex h-12 w-12 items-center justify-center rounded-md border border-cyan-300/20 bg-cyan-300/10 text-cyan-200">
              <feature.icon className="h-5 w-5" />
            </div>
            <h3 className="mt-8 text-2xl font-semibold tracking-normal text-white">{feature.title}</h3>
            <p className="mt-4 max-w-xl leading-7 text-slate-400">{feature.body}</p>
            <div className="mt-8 h-1 rounded-full bg-white/10">
              <div className="h-full w-2/3 rounded-full bg-gradient-to-r from-cyan-300 via-violet-300 to-emerald-300 transition-all duration-500 group-hover:w-full" />
            </div>
          </motion.article>
        ))}
      </div>
    </Section>
  );
}

function DashboardShowcase({ reduceMotion }) {
  return (
    <motion.div
      animate={reduceMotion ? false : { y: [0, -12, 0] }}
      transition={{ duration: 7, repeat: Infinity, ease: "easeInOut" }}
      className="relative mx-auto max-w-2xl"
    >
      <div className="absolute -inset-10 rounded-full bg-cyan-300/15 blur-3xl" />
      <Card className="relative overflow-hidden border-white/14 bg-slate-950/70">
        <CardContent className="p-0">
          <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
            <div>
              <p className="text-sm font-medium text-slate-400">Enterprise dashboard</p>
              <h2 className="text-xl font-semibold tracking-normal">Workforce Command</h2>
            </div>
            <Badge className="border-emerald-300/20 bg-emerald-300/10 text-emerald-100">Live</Badge>
          </div>
          <div className="grid gap-4 p-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              {dashboardCards.map(([title, value, delta, Icon]) => (
                <Card key={title} className="bg-white/[0.045]">
                  <CardContent className="p-4">
                    <Icon className="h-5 w-5 text-cyan-200" />
                    <div className="mt-5 text-3xl font-semibold">{value}</div>
                    <div className="mt-1 flex items-center justify-between text-xs text-slate-400">
                      <span>{title}</span>
                      <span className="text-emerald-300">{delta}</span>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.3fr_0.7fr]">
              <Card className="bg-white/[0.045]">
                <CardContent className="h-72 p-4">
                  <MiniAreaChart data={analyticsData} dataKey="output" color="#22d3ee" />
                </CardContent>
              </Card>
              <Card className="bg-white/[0.045]">
                <CardContent className="grid h-72 content-between p-5">
                  <div>
                    <p className="text-sm text-slate-400">AI risk radar</p>
                    <div className="mt-2 text-4xl font-semibold">Low</div>
                  </div>
                  <RiskDial value={84} />
                  <p className="text-sm leading-6 text-slate-400">Attendance, workload, and task aging are inside target ranges.</p>
                </CardContent>
              </Card>
            </div>
          </div>
        </CardContent>
      </Card>
      <FloatingMiniCard className="-left-8 -top-5" icon={Fingerprint} title="Role security" value="12 policies" />
      <FloatingMiniCard className="-right-6 bottom-10" icon={Orbit} title="Org graph" value="8 branches" />
    </motion.div>
  );
}

function FloatingMiniCard({ className, icon: Icon, title, value }) {
  return (
    <div className={cn("absolute hidden rounded-lg border border-white/14 bg-white/10 p-4 shadow-2xl backdrop-blur-2xl lg:block", className)}>
      <Icon className="h-5 w-5 text-cyan-200" />
      <div className="mt-3 text-sm font-semibold">{title}</div>
      <div className="mt-1 text-xs text-slate-400">{value}</div>
    </div>
  );
}

function DashboardDeepDive() {
  return (
    <Section id="showcase" eyebrow="Dashboard showcase" title="A floating 3D workspace for every operating rhythm.">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {["People", "Projects", "Approvals"].map((item, index) => (
          <motion.div
            key={item}
            initial={{ opacity: 0, y: 32 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ delay: index * 0.08 }}
            whileHover={{ y: -10, rotateX: 5, rotateY: index === 1 ? 0 : index === 0 ? -4 : 4 }}
            className="rounded-lg border border-white/10 bg-white/[0.055] p-5 shadow-[0_28px_90px_rgba(0,0,0,0.34)] backdrop-blur-2xl"
          >
            <div className="flex items-center justify-between">
              <Badge>{item}</Badge>
              <span className="text-xs text-slate-500">0{index + 1}</span>
            </div>
            <div className="mt-8 h-44 rounded-lg border border-white/10 bg-gradient-to-br from-white/14 to-white/[0.02] p-4">
              <div className="flex h-full items-end gap-2">
                {[42, 66, 54, 82, 72, 90].map((height) => (
                  <div key={height} className="w-full rounded-t-md bg-gradient-to-t from-cyan-500 to-white" style={{ height: `${height}%` }} />
                ))}
              </div>
            </div>
            <h3 className="mt-6 text-2xl font-semibold">{item} intelligence</h3>
            <p className="mt-3 leading-7 text-slate-400">Purpose-built views for leaders who need context, speed, and confidence before decisions move.</p>
          </motion.div>
        ))}
      </div>
    </Section>
  );
}

function AnalyticsSection({ chartMode, setChartMode }) {
  return (
    <Section id="analytics" eyebrow="Interactive analytics" title="Charts that turn operational noise into a signal leaders can use.">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.2fr_0.8fr]">
        <Card className="bg-slate-950/60">
          <CardContent className="p-5">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div>
                <h3 className="text-2xl font-semibold">Performance telemetry</h3>
                <p className="mt-2 text-sm text-slate-400">Switch between output and focus patterns.</p>
              </div>
              <div className="flex rounded-md border border-white/10 bg-white/5 p-1">
                {["output", "focus"].map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setChartMode(mode)}
                    className={cn("rounded-md px-4 py-2 text-sm font-semibold capitalize text-slate-400 transition", chartMode === mode && "bg-cyan-300 text-slate-950")}
                  >
                    {mode}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-8 h-80">
              <MiniLineChart data={analyticsData} dataKey={chartMode} color={chartMode === "output" ? "#22d3ee" : "#a78bfa"} />
            </div>
          </CardContent>
        </Card>
        <Card className="bg-slate-950/60">
          <CardContent className="p-5">
            <h3 className="text-2xl font-semibold">Team utilization</h3>
            <p className="mt-2 text-sm text-slate-400">Hover the chart for department-level context.</p>
            <div className="mt-8 h-80">
              <MiniBarChart data={utilizationData} />
            </div>
          </CardContent>
        </Card>
      </div>
    </Section>
  );
}

function AiAssistant() {
  return (
    <Section eyebrow="AI assistant" title="Ask MyHub what changed, what matters, and who needs attention.">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[0.9fr_1.1fr]">
        <Card className="bg-white/[0.055]">
          <CardContent className="p-6">
            <div className="flex h-14 w-14 items-center justify-center rounded-md border border-cyan-300/20 bg-cyan-300/10 text-cyan-200">
              <Bot className="h-7 w-7" />
            </div>
            <h3 className="mt-8 text-3xl font-semibold">A private HR analyst for every leader.</h3>
            <p className="mt-4 leading-8 text-slate-400">
              Surface late updates, overloaded employees, unusual leave patterns, stale tasks, and team risks in natural language.
            </p>
            <div className="mt-8 grid gap-3">
              {["Summarize today’s delivery risks", "Find teams with low update compliance", "Draft a manager follow-up"].map((prompt) => (
                <div key={prompt} className="flex items-center gap-3 rounded-md border border-white/10 bg-white/[0.045] p-3 text-sm text-slate-300">
                  <WandSparkles className="h-4 w-4 text-violet-200" />
                  {prompt}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
        <Card className="overflow-hidden bg-slate-950/70">
          <CardContent className="p-0">
            <div className="border-b border-white/10 p-5">
              <Badge>
                <BrainCircuit className="h-3.5 w-3.5" />
                Assistant preview
              </Badge>
            </div>
            <div className="grid gap-4 p-5">
              <ChatBubble role="user">Which departments need attention this week?</ChatBubble>
              <ChatBubble>
                Operations is trending 14% above normal task load, while Sales has 9 overdue work updates. I recommend reviewing Team Delta capacity and triggering a follow-up workflow.
              </ChatBubble>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {["Capacity risk", "Update gaps", "Leave overlap"].map((label, index) => (
                  <div key={label} className="rounded-md border border-white/10 bg-white/[0.045] p-4">
                    <div className="text-sm text-slate-400">{label}</div>
                    <div className="mt-3 text-2xl font-semibold">{[14, 9, 6][index]}</div>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </Section>
  );
}

function ChatBubble({ role = "assistant", children }) {
  return (
    <div className={cn("max-w-[88%] rounded-lg border p-4 text-sm leading-7", role === "user" ? "ml-auto border-cyan-300/20 bg-cyan-300/10 text-cyan-50" : "border-white/10 bg-white/[0.055] text-slate-300")}>
      <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase text-slate-500">
        <MessageSquareText className="h-3.5 w-3.5" />
        {role}
      </div>
      {children}
    </div>
  );
}

function Testimonials({ active, index, setIndex }) {
  const next = () => setIndex((index + 1) % testimonials.length);
  const prev = () => setIndex((index - 1 + testimonials.length) % testimonials.length);

  return (
    <Section eyebrow="Testimonials" title="Loved by operators who want speed without losing control.">
      <Card className="mx-auto max-w-4xl bg-white/[0.055]">
        <CardContent className="p-6 sm:p-10">
          <div className="flex gap-1 text-cyan-200">
            {Array.from({ length: 5 }).map((_, star) => (
              <Star key={star} className="h-5 w-5 fill-current" />
            ))}
          </div>
          <motion.p
            key={active.quote}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            className="mt-8 text-2xl font-medium leading-10 text-white"
          >
            “{active.quote}”
          </motion.p>
          <div className="mt-8 flex flex-col justify-between gap-5 sm:flex-row sm:items-center">
            <div>
              <div className="font-semibold">{active.name}</div>
              <div className="mt-1 text-sm text-slate-400">{active.role}</div>
            </div>
            <div className="flex gap-2">
              <Button variant="secondary" size="icon" onClick={prev} aria-label="Previous testimonial">
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <Button variant="secondary" size="icon" onClick={next} aria-label="Next testimonial">
                <ChevronRight className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </Section>
  );
}

function Pricing() {
  return (
    <Section id="pricing" eyebrow="Enterprise pricing" title="Simple packages for teams that value adoption, security, and scale.">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {pricing.map((plan) => (
          <Card key={plan.name} className={cn("relative bg-white/[0.055]", plan.featured && "border-cyan-300/35 bg-cyan-300/[0.08] shadow-[0_0_80px_rgba(34,211,238,0.16)]")}>
            <CardContent className="p-6">
              {plan.featured && <Badge className="mb-5 border-cyan-300/30 bg-cyan-300/15">Recommended</Badge>}
              <h3 className="text-2xl font-semibold">{plan.name}</h3>
              <p className="mt-3 min-h-14 leading-7 text-slate-400">{plan.description}</p>
              <div className="mt-8">
                <span className="text-5xl font-semibold">{plan.price}</span>
                <span className="ml-2 text-sm text-slate-400">{plan.sub}</span>
              </div>
              <div className="mt-8 grid gap-3">
                {plan.features.map((feature) => (
                  <div key={feature} className="flex items-center gap-3 text-sm text-slate-300">
                    <Check className="h-4 w-4 text-cyan-200" />
                    {feature}
                  </div>
                ))}
              </div>
              <Button asChild variant={plan.featured ? "primary" : "secondary"} className="mt-8 w-full">
                <Link to="/admin/login">Talk to sales</Link>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
    </Section>
  );
}

function FinalCta() {
  return (
    <section className="relative z-10 mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
      <Card className="overflow-hidden border-cyan-300/20 bg-white/[0.07]">
        <CardContent className="relative p-8 sm:p-12 lg:p-16">
          <div className="absolute right-0 top-0 h-64 w-64 rounded-full bg-cyan-300/20 blur-3xl" />
          <div className="relative max-w-3xl">
            <Badge>
              <CircleDollarSign className="h-3.5 w-3.5" />
              Conversion-ready rollout
            </Badge>
            <h2 className="mt-6 text-4xl font-semibold leading-tight sm:text-6xl">Give every leader a sharper view of work.</h2>
            <p className="mt-5 text-lg leading-8 text-slate-300">Launch an enterprise-grade employee operating system with the polish of a premium product and the practicality of a daily workflow tool.</p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Button asChild size="lg">
                <Link to="/admin/login">Start now <ArrowRight className="h-4 w-4" /></Link>
              </Button>
              <Button asChild variant="secondary" size="lg">
                <Link to="/super-admin/login">Enterprise console</Link>
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </section>
  );
}

function Footer() {
  return (
    <footer className="relative z-10 border-t border-white/10 px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto flex max-w-7xl flex-col justify-between gap-6 text-sm text-slate-400 lg:flex-row lg:items-center">
        <Link to="/" className="flex items-center gap-3 text-white">
          <img className="h-9 w-9 rounded-md object-contain" src="/myhub-logo.png" alt="" />
          <span className="font-semibold">MyHub</span>
        </Link>
        <div className="flex flex-wrap gap-5">
          <a href="#features">Features</a>
          <a href="#analytics">Analytics</a>
          <a href="#pricing">Pricing</a>
          <Link to="/admin/login">Login</Link>
        </div>
      </div>
    </footer>
  );
}

function Section({ id, eyebrow, title, children }) {
  return (
    <motion.section
      id={id}
      variants={section}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, margin: "-120px" }}
      className="relative z-10 mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8"
    >
      <div className="mx-auto mb-12 max-w-3xl text-center">
        <Badge>{eyebrow}</Badge>
        <h2 className="mt-6 text-4xl font-semibold leading-tight tracking-normal text-white sm:text-5xl">{title}</h2>
      </div>
      {children}
    </motion.section>
  );
}

function getChartPoints(data, dataKey, width = 320, height = 160, padding = 18) {
  const values = data.map((item) => item[dataKey]);
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 100);
  const span = Math.max(max - min, 1);
  return data.map((item, index) => {
    const x = padding + (index * (width - padding * 2)) / Math.max(data.length - 1, 1);
    const y = height - padding - ((item[dataKey] - min) / span) * (height - padding * 2);
    return { ...item, x, y };
  });
}

function MiniAreaChart({ data, dataKey, color }) {
  const points = getChartPoints(data, dataKey);
  const line = points.map((point) => `${point.x},${point.y}`).join(" ");
  const area = `18,142 ${line} 302,142`;

  return (
    <svg className="h-full w-full" viewBox="0 0 320 160" role="img" aria-label="Output trend">
      <defs>
        <linearGradient id="landingAreaFill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="5%" stopColor={color} stopOpacity="0.55" />
          <stop offset="95%" stopColor={color} stopOpacity="0.02" />
        </linearGradient>
      </defs>
      {[40, 80, 120].map((y) => (
        <line key={y} x1="18" x2="302" y1={y} y2={y} stroke="rgba(255,255,255,0.07)" />
      ))}
      <polygon points={area} fill="url(#landingAreaFill)" />
      <polyline points={line} fill="none" stroke={color} strokeLinecap="round" strokeLinejoin="round" strokeWidth="4" />
      {points.map((point) => (
        <g key={point.day}>
          <circle cx={point.x} cy={point.y} r="4" fill="#030712" stroke={color} strokeWidth="3" />
          <text x={point.x} y="154" textAnchor="middle" fill="#64748b" fontSize="10">{point.day}</text>
        </g>
      ))}
    </svg>
  );
}

function MiniLineChart({ data, dataKey, color }) {
  const primary = getChartPoints(data, dataKey, 320, 180, 22);
  const risk = getChartPoints(data, "risk", 320, 180, 22);

  return (
    <svg className="h-full w-full" viewBox="0 0 320 180" role="img" aria-label="Performance telemetry">
      {[40, 80, 120, 160].map((y) => (
        <line key={y} x1="22" x2="298" y1={y} y2={y} stroke="rgba(255,255,255,0.07)" />
      ))}
      <polyline points={risk.map((point) => `${point.x},${point.y}`).join(" ")} fill="none" stroke="#fb7185" strokeDasharray="5 5" strokeWidth="2" />
      <polyline points={primary.map((point) => `${point.x},${point.y}`).join(" ")} fill="none" stroke={color} strokeLinecap="round" strokeLinejoin="round" strokeWidth="4" />
      {primary.map((point) => (
        <g key={point.day}>
          <circle cx={point.x} cy={point.y} r="4" fill="#030712" stroke={color} strokeWidth="3" />
          <text x={point.x} y="174" textAnchor="middle" fill="#64748b" fontSize="10">{point.day}</text>
        </g>
      ))}
    </svg>
  );
}

function MiniBarChart({ data }) {
  return (
    <div className="grid h-full grid-cols-4 items-end gap-4">
      {data.map((item) => (
        <div key={item.name} className="flex h-full min-w-0 flex-col justify-end gap-3">
          <div className="relative min-h-0 flex-1 rounded-md border border-white/10 bg-white/[0.035]">
            <div
              className="absolute bottom-0 left-0 right-0 rounded-md"
              style={{ height: `${item.value}%`, background: `linear-gradient(to top, ${item.fill}88, ${item.fill})` }}
              title={`${item.name}: ${item.value}%`}
            />
          </div>
          <div className="truncate text-center text-xs font-semibold text-slate-400">{item.name}</div>
        </div>
      ))}
    </div>
  );
}

function RiskDial({ value }) {
  return (
    <div className="mx-auto grid h-36 w-36 place-items-center rounded-full" style={{ background: `conic-gradient(#22d3ee ${value}%, rgba(255,255,255,0.08) 0)` }}>
      <div className="grid h-24 w-24 place-items-center rounded-full bg-slate-950 text-2xl font-semibold text-white">{value}%</div>
    </div>
  );
}
