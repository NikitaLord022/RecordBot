import { AppRoot } from "@telegram-apps/telegram-ui";
import { AnimatePresence } from "framer-motion";
import { useEffect, useState } from "react";
import { ApiError, api } from "./api/client";
import { PageTransition } from "./components/PageTransition";
import { Progress } from "./components/Progress";
import { ErrorState, SkeletonList } from "./components/states";
import { useBackButton } from "./hooks/useBackButton";
import { ConfirmStep } from "./steps/ConfirmStep";
import { DateStep } from "./steps/DateStep";
import { DoctorStep } from "./steps/DoctorStep";
import { PatientStep } from "./steps/PatientStep";
import { ServiceStep } from "./steps/ServiceStep";
import { SuccessStep } from "./steps/SuccessStep";
import { TimeStep } from "./steps/TimeStep";
import { type StepKey, stepNumber, useBooking } from "./store/booking";
import { isTelegram, tg } from "./telegram/webapp";

const STEP_COMPONENTS: Record<StepKey, () => JSX.Element> = {
  service: ServiceStep,
  doctor: DoctorStep,
  date: DateStep,
  time: TimeStep,
  patient: PatientStep,
  confirm: ConfirmStep,
  success: SuccessStep,
};

export function App() {
  const { step, direction, back } = useBooking();
  const [authState, setAuthState] = useState<"loading" | "ok" | "error">(
    "loading",
  );
  const [authError, setAuthError] = useState("");

  const doAuth = () => {
    setAuthState("loading");
    api
      .auth()
      .then(() => setAuthState("ok"))
      .catch((e) => {
        setAuthError(e instanceof ApiError ? e.message : "Ошибка авторизации");
        setAuthState("error");
      });
  };

  useEffect(() => {
    if (!isTelegram) {
      setAuthError(
        "Откройте приложение из Telegram — здесь нет данных авторизации.",
      );
      setAuthState("error");
      return;
    }
    doAuth();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Нативная BackButton: видна на промежуточных шагах, шаг назад по флоу.
  useBackButton(step !== "service" && step !== "success", back);

  const Current = STEP_COMPONENTS[step];

  return (
    <AppRoot
      appearance={tg?.colorScheme ?? "light"}
      platform={
        tg?.platform === "ios" || tg?.platform === "macos" ? "ios" : "base"
      }
    >
      <div className="screen">
        {authState !== "ok" ? (
          <>
            {authState === "loading" && <SkeletonList rows={4} />}
            {authState === "error" && <ErrorState message={authError} onRetry={doAuth} />}
          </>
        ) : (
          <>
            <Progress step={stepNumber(step)} />
            <AnimatePresence mode="wait" custom={direction}>
              <PageTransition keyId={step} direction={direction}>
                <Current />
              </PageTransition>
            </AnimatePresence>
          </>
        )}
      </div>
    </AppRoot>
  );
}
