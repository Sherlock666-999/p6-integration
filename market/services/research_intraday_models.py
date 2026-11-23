"""Fixed six-feature M1 estimators. Offline research, never a daily runtime."""
from datetime import datetime, timedelta
from decimal import Decimal
import math
from statistics import mean, pstdev

from market.services.daily_forecast_research import _fit_calibrator, _sigmoid, _solve_linear
from market.services.research_intraday_inputs import FEATURE_NAMES, FEATURE_VERSION
from market.services.research_intraday_observations import intraday_target
from market.services.research_price_store import _utc
from market.services.research_shadow_models import check_sha, sha
from market.services.research_target_contracts import decode_profile
from market.services.research_total_return import TAIPEI


SCHEMA = 'intraday-fixed-cash-model-v1'
RECIPE = 'm1-six-feature-logistic05-ridge1-platt005-v1'
PARAMETERS = dict(logistic_l2=0.5, ridge_l2=1.0, calibrator_l2=0.05)


def vector(features):
    if not isinstance(features, dict) or set(features) != set(FEATURE_NAMES):
        raise ValueError('Independent M1 six-feature schema required')
    values = []
    for name in FEATURE_NAMES:
        value = features[name]
        if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
            raise ValueError('Finite numeric M1 feature required')
        value = float(value)
        if not math.isfinite(value):
            raise ValueError('Finite numeric M1 feature required')
        values.append(value)
    return tuple(values)


def validate_example(row, *, horizon, target, cutoff):
    """Check the adapter boundary; source certification remains in the builder."""
    keys = {'sample_key', 'signal_at', 'actual_signal_at', 'label_end_at',
            'label_available_at', 'observed_at', 'features', 'label_win',
            'net_total_return', 'max_adverse_wealth_bound', 'observation_sha256',
            'feature_sha256', 'label_input_sha256'}
    if not isinstance(row, dict) or set(row) != keys or type(horizon) is not int or horizon not in (3, 5):
        raise ValueError('Verified M1 example contract required')
    if target != intraday_target(decode_profile(target['cost_profile'])):
        raise ValueError('Independent M1 target required')
    signal, actual, end, available, observed = (
        datetime.fromisoformat(row[key]) for key in
        ('signal_at', 'actual_signal_at', 'label_end_at', 'label_available_at', 'observed_at'))
    for value in (signal, actual, end, available, observed, cutoff):
        _utc(value)
    if (not signal <= actual <= signal + timedelta(minutes=5)
            or not actual < end <= available <= observed <= cutoff
            or signal.astimezone(TAIPEI).strftime('%H:%M:%S.%f') not in
            {'10:30:00.000000', '11:30:00.000000', '12:30:00.000000'}):
        raise ValueError('M1 observed signal and mature label time chain required')
    for key in ('sample_key', 'observation_sha256', 'feature_sha256', 'label_input_sha256'):
        check_sha(row[key])
    if row['sample_key'] != sha(dict(exchange='TWSE', symbol='2330', signal_at=_utc(signal),
                                      horizon=horizon, target=target)):
        raise ValueError('M1 sample identity does not match its target and horizon')
    if any(type(row[key]) is not str for key in ('net_total_return', 'max_adverse_wealth_bound')):
        raise ValueError('Exact cash labels require Decimal text')
    outcome, adverse = map(Decimal, (row['net_total_return'], row['max_adverse_wealth_bound']))
    if (not outcome.is_finite() or not adverse.is_finite() or outcome < -1
            or not -1 <= adverse <= 0 or type(row['label_win']) is not int
            or row['label_win'] != int(outcome > 0)):
        raise ValueError('Invalid M1 cash outcome')
    vector(row['features'])
    return row


def _design(rows, means, scales):
    return [(1.0,) + tuple((value - means[i]) / scales[i]
                          for i, value in enumerate(vector(row['features']))) for row in rows]


def _linear(parameters, values):
    return sum(a * b for a, b in zip(parameters, values))


def _fit_logistic(matrix, labels):
    dimension = len(FEATURE_NAMES) + 1
    coefficients = [math.log((sum(labels) + .5) / (len(labels) - sum(labels) + .5))] + [0.0] * (dimension - 1)
    for _ in range(35):
        gradient = [0.0] * dimension
        hessian = [[0.0] * dimension for _ in range(dimension)]
        for values, label in zip(matrix, labels):
            probability = _sigmoid(_linear(coefficients, values))
            weight = probability * (1 - probability)
            for left in range(dimension):
                gradient[left] += (label - probability) * values[left]
                for right in range(dimension):
                    hessian[left][right] += weight * values[left] * values[right]
        for column in range(1, dimension):
            gradient[column] -= PARAMETERS['logistic_l2'] * coefficients[column]
            hessian[column][column] += PARAMETERS['logistic_l2']
        delta = _solve_linear(hessian, gradient)
        if delta is None:
            raise ValueError('M1 logistic solve unavailable')
        delta = [max(-3.0, min(3.0, value)) for value in delta]
        coefficients = [value + change for value, change in zip(coefficients, delta)]
        if max(map(abs, delta)) < 1e-7:
            break
    return coefficients


def _fit_ridge(matrix, targets):
    dimension = len(FEATURE_NAMES) + 1
    gram = [[0.0] * dimension for _ in range(dimension)]
    cross = [0.0] * dimension
    for values, target in zip(matrix, targets):
        for left in range(dimension):
            cross[left] += values[left] * target
            for right in range(dimension):
                gram[left][right] += values[left] * values[right]
    for column in range(1, dimension):
        gram[column][column] += PARAMETERS['ridge_l2']
    coefficients = _solve_linear(gram, cross)
    if coefficients is None:
        raise ValueError('M1 Ridge solve unavailable')
    return coefficients


def fit_intraday_model(training, calibration, *, horizon, target, trained_at, training_intent):
    """Only the orchestrator's purged training and later calibration rows fit."""
    _utc(trained_at)
    for row in [*training, *calibration]:
        validate_example(row, horizon=horizon, target=target, cutoff=trained_at)
    keys = [row['sample_key'] for row in [*training, *calibration]]
    if (len(training) < 100 or len(calibration) < 30 or len(training) + len(calibration) > 10000
            or len(keys) != len(set(keys))
            or len({datetime.fromisoformat(row['signal_at']).astimezone(TAIPEI).date() for row in training}) < 40
            or len({datetime.fromisoformat(row['signal_at']).astimezone(TAIPEI).date() for row in calibration}) < 10
            or len({row['label_win'] for row in training}) != 2
            or len({row['label_win'] for row in calibration}) != 2
            or max(datetime.fromisoformat(row['observed_at']) for row in training)
            >= min(datetime.fromisoformat(row['signal_at']) for row in calibration)):
        raise ValueError('Qualified chronological M1 training and calibration required')
    values = [vector(row['features']) for row in training]
    means = [mean(row[i] for row in values) for i in range(len(FEATURE_NAMES))]
    scales = [pstdev(row[i] for row in values) or 1.0 for i in range(len(FEATURE_NAMES))]
    scales = [value if value > 1e-12 else 1.0 for value in scales]
    matrix = _design(training, means, scales)
    logistic = _fit_logistic(matrix, [row['label_win'] for row in training])
    calibrator = _fit_calibrator([_linear(logistic, values) for values in _design(calibration, means, scales)],
                                 [row['label_win'] for row in calibration])
    if calibrator is None:
        raise ValueError('M1 chronological calibrator unavailable')
    artifact = dict(schema=SCHEMA, recipe=RECIPE, status='research_only', research_only=True,
        servable=False, predictive_edge_verified=False, horizon=horizon, exchange='TWSE', symbol='2330',
        feature_version=FEATURE_VERSION, feature_names=list(FEATURE_NAMES), target_contract=target,
        trained_at=_utc(trained_at), training_intent_sha256=training_intent, training_parameters=dict(PARAMETERS),
        training_sha256=sha(training), calibration_sha256=sha(calibration),
        training_count=len(training), calibration_count=len(calibration),
        fit_labels_observed_until=_utc(max(datetime.fromisoformat(row['observed_at'])
                                           for row in [*training, *calibration])),
        means=means, scales=scales, logistic=logistic,
        ridge_return=_fit_ridge(matrix, [float(row['net_total_return']) for row in training]),
        ridge_adverse=_fit_ridge(matrix, [float(row['max_adverse_wealth_bound']) for row in training]),
        calibrator=list(calibrator), baseline=dict(probability=mean(row['label_win'] for row in training),
            net_return=mean(float(row['net_total_return']) for row in training),
            max_adverse=mean(float(row['max_adverse_wealth_bound']) for row in training)),
        evidence_scope='verified_retained_M1_examples_not_independent_statistical_qualification')
    artifact['model_sha256'] = sha(artifact)
    validate_intraday_model(artifact)
    return artifact


def validate_intraday_model(artifact):
    if (not isinstance(artifact, dict) or artifact.get('schema') != SCHEMA or artifact.get('recipe') != RECIPE
            or artifact.get('feature_version') != FEATURE_VERSION or artifact.get('feature_names') != list(FEATURE_NAMES)
            or artifact.get('status') != 'research_only' or artifact.get('research_only') is not True
            or artifact.get('servable') is not False or artifact.get('predictive_edge_verified') is not False
            or (artifact.get('exchange'), artifact.get('symbol')) != ('TWSE', '2330')
            or type(artifact.get('horizon')) is not int or artifact['horizon'] not in (3, 5)
            or artifact.get('training_parameters') != PARAMETERS
            or artifact.get('model_sha256') != sha({k: v for k, v in artifact.items() if k != 'model_sha256'})):
        raise ValueError('Independent frozen M1 artifact required')
    if artifact['target_contract'] != intraday_target(decode_profile(artifact['target_contract']['cost_profile'])):
        raise ValueError('M1 artifact target mismatch')
    for key in ('training_intent_sha256', 'training_sha256', 'calibration_sha256'):
        check_sha(artifact[key])
    trained = datetime.fromisoformat(artifact['trained_at'])
    observed = datetime.fromisoformat(artifact['fit_labels_observed_until'])
    if _utc(observed) > _utc(trained):
        raise ValueError('Model predates its actual fit inputs')
    for key, size in (('means', 6), ('scales', 6), ('logistic', 7), ('ridge_return', 7), ('ridge_adverse', 7), ('calibrator', 2)):
        values = artifact[key]
        if (not isinstance(values, list) or len(values) != size
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)):
            raise ValueError('Finite M1 model dimensions required')
    if (min(artifact['scales']) <= 0 or not 0 < artifact['baseline']['probability'] < 1
            or set(artifact['baseline']) != {'probability', 'net_return', 'max_adverse'}
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in artifact['baseline'].values())
            or type(artifact.get('training_count')) is not int or artifact['training_count'] < 100
            or type(artifact.get('calibration_count')) is not int or artifact['calibration_count'] < 30):
        raise ValueError('Invalid M1 scaling or frequency baseline')
    return artifact


def predict_intraday_model(artifact, *, features):
    """Offline scoring only; this artifact has no serving or shadow lifetime."""
    validate_intraday_model(artifact)
    row = (1.0, *((value - artifact['means'][i]) / artifact['scales'][i]
                  for i, value in enumerate(vector(features))))
    logit = _linear(artifact['logistic'], row)
    a, b = artifact['calibrator']
    result = dict(raw_probability=_sigmoid(logit), calibrated_probability=_sigmoid(a + b * logit),
        predicted_net_return=_linear(artifact['ridge_return'], row),
        predicted_max_adverse=_linear(artifact['ridge_adverse'], row), servable=False)
    if any(not math.isfinite(value) for key, value in result.items() if key != 'servable'):
        raise ValueError('M1 score is nonfinite')
    return result


def evaluate_intraday_model(artifact, rows, *, evaluation_as_of):
    """Fixed descriptive losses, with same-day counts; no parameter selection."""
    validate_intraday_model(artifact)
    cutoff = datetime.fromisoformat(artifact['fit_labels_observed_until'])
    for row in rows:
        validate_example(row, horizon=artifact['horizon'], target=artifact['target_contract'], cutoff=evaluation_as_of)
        if datetime.fromisoformat(row['signal_at']) <= cutoff:
            raise ValueError('M1 evaluation precedes the last fit label observation')
    scored = [predict_intraday_model(artifact, features=row['features']) for row in rows]
    if not rows:
        raise ValueError('M1 evaluation requires retained examples')
    wins = [row['label_win'] for row in rows]
    def losses(probabilities):
        clipped = [max(1e-8, min(1 - 1e-8, p)) for p in probabilities]
        return dict(brier=mean((p - y) ** 2 for p, y in zip(probabilities, wins)),
            logloss=-mean(y * math.log(p) + (1 - y) * math.log(1 - p) for p, y in zip(clipped, wins)))
    output = dict(count=len(rows), signal_dates=len({datetime.fromisoformat(row['signal_at']).astimezone(TAIPEI).date() for row in rows}),
        input_sha256=sha(rows), raw=losses([score['raw_probability'] for score in scored]),
        calibrated=losses([score['calibrated_probability'] for score in scored]),
        frequency_baseline=losses([artifact['baseline']['probability']] * len(rows)),
        historical_research_not_prospective_or_blind=True, independent_samples_assumed=False,
        predictive_edge_verified=False, servable=False)
    for label, score, baseline, name in (
        ('net_total_return', 'predicted_net_return', 'net_return', 'net_return'),
        ('max_adverse_wealth_bound', 'predicted_max_adverse', 'max_adverse', 'adverse')):
        actual = [float(row[label]) for row in rows]
        output[name] = dict(rmse=math.sqrt(mean((r[score] - y) ** 2 for r, y in zip(scored, actual))),
            mean_baseline_rmse=math.sqrt(mean((artifact['baseline'][baseline] - y) ** 2 for y in actual)))
    return output
