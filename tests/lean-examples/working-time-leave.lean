import Panformal.Kernel

/-! Annual leave under the Working Time Regulations 1998, regulations 13, 13A and 14.
A sketch of how the leave rules fit together; wording is mine, not the statute's. -/

namespace WorkingTime
open Panformal

def worker : Party := .mk "worker" "worker" none
def employer : Party := .mk "employer" "employer" none

section Leave

/-- Four weeks a year (regulation 13(1)). -/
def basicLeave : Statement := {
  id := "reg13-1"
  kind := .right
  bearer := worker
  counterparty := employer
  action := "take four weeks' annual leave in each leave year"
  timing := [{ kind := .recurring, text := "in each leave year",
               bound := some { value := 1, unit := .year } }]
}

/-- On top of that, 1.6 weeks (regulation 13A(2)(e)). -/
def additionalLeave : Statement := {
  id := "reg13A-2"
  kind := .right
  bearer := worker
  counterparty := employer
  action := "take additional leave"
  object := "1.6 weeks in each leave year"
  conditions := (.reference "the worker is entitled to leave under regulation 13" "reg13-1" : Cond)
  timing := [{ kind := .period, text := "1.6 weeks", bound := some ⟨⟨16, 1⟩, .week⟩ }]
}

end Leave

/-- No pay in lieu of the regulation 13 leave while the job goes on (regulation 13(9)(b)). -/
def noPayInLieu : Statement := {
  id := "reg13-9"
  kind := .prohibition
  bearer := employer
  action := "replace the worker's regulation 13 leave with a payment in lieu"
  conditions := some (.not (.fact "the worker's employment is terminated"))
}

/-- When the job ends part-way through the year, untaken leave is paid (regulation 14). -/
def payOnTermination : Statement := {
  id := "reg14"
  kind := .obligation
  bearer := employer
  counterparty := worker
  action := "make a payment in lieu of leave the worker has not taken"
  conditions := Cond.and [.fact "the worker's employment is terminated during the leave year",
                          .judgement "the worker has leave outstanding on the termination date"]
  conditionsClosed := true
  relations := [{ type := .overrides, target := "reg13-9", basis := .inferred }]
}

def wtr : Document := {
  source := { id := "http://www.legislation.gov.uk/uksi/1998/1833", language := "en" }
  parties := [worker, employer]
  norms := [.single basicLeave, .single additionalLeave, .single noPayInLieu,
            .single payOnTermination]
}

end WorkingTime
