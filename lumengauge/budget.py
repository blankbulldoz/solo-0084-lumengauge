from .contributions import loss_trace
from .intervals import subtract
from .margins import evaluate


def calculate(context, channel, direction):
    tx, rx = context.endpoints(channel, direction)
    nm = tx['tx_nm']
    losses = loss_trace(context, channel, direction, nm)
    result = {'direction': direction, 'nm': nm, 'transmitter': tx['id'], 'receiver': rx['id'],
              'tx': tx['tx'], 'rx': rx['rx'], 'loss_trace': losses, 'prediction': None}
    if nm != rx['rx_nm']:
        return {**result, 'state': 'wavelength'}
    if losses['total'] is None:
        return {**result, 'state': 'unknown'}
    prediction = subtract(tx['tx'], losses['total'])
    return {**result, 'prediction': prediction, **evaluate(prediction, rx['rx'], rx['reserve'])}
