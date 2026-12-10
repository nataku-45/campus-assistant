import type { Certificate } from "../api/types";
import { certificateTitle, certificateTone, certificateVerifiedText } from "../lib/certificate";

export function CertificateBox({ certificate }: { certificate: Certificate }) {
  const tone = certificateTone(certificate.status);
  return (
    <div className="cert-box" data-tone={tone}>
      <div className="cert-box-title">
        <span className="cert-dot" aria-hidden="true" />
        {certificateTitle(certificate.status)}
      </div>
      {certificate.status === "confirmed_yes" ? (
        <>
          <p>{certificateVerifiedText(certificate.verified_at)}</p>
          {certificate.issuer ? <p>Кто подтверждает: {certificate.issuer}</p> : null}
          {certificate.eligibility ? <p>Кому выдают: {certificate.eligibility}</p> : null}
          {certificate.note ? <p>Основание: {certificate.note}</p> : null}
        </>
      ) : null}
      {certificate.status === "confirmed_no" ? (
        <>
          <p>{certificateVerifiedText(certificate.verified_at)}</p>
          {certificate.note ? <p>Основание: {certificate.note}</p> : null}
        </>
      ) : null}
      {certificate.status === "unknown" ? (
        <p>
          Организатор ещё не подтверждал наличие или отсутствие служебного пропуска. Мы не показываем
          «да» без подтверждения.
        </p>
      ) : null}
    </div>
  );
}
